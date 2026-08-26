<#
.SYNOPSIS
    Imports dummy test run results into an EXISTING Azure DevOps Test Plan,
    for the same 14 test cases created by import_ado.ps1.

.DESCRIPTION
    Reads ADO_Import_TestRuns.csv (Run Name, Run Date, External ID, Outcome,
    Comment) and, per unique "Run Name":
      1. Resolves each External ID to its real ADO Test Case work item
         (by Title, looked up in ADO_Import_TestCases_and_Requirements.csv -
         same matching approach as import_ado.ps1's Resolve-ExistingId).
      2. Makes sure that work item is a Test Point in the target suite
         (adding it if missing - a test result can only show up in the
         Test Plan/Test hub if it is tied to a real Test Point; see
         .NOTES).
      3. Creates one Test Run against those points, patches in the outcome
         + comment for each result, and marks the run Completed.

    Unlike import_ado.ps1 (which only needs `az boards`, covered by the
    azure-devops CLI extension), Test Plans/Points/Runs are NOT covered by
    that extension, so this script talks to the Azure DevOps Test REST API
    directly using a PAT (Basic auth) - see .NOTES.

    The script lists the Test Plans that already exist in the project, asks
    you to pick one, and asks for an explicit y/N confirmation before
    creating anything.

.NOTES
    Requires:
      - Azure CLI with the azure-devops extension, already logged in
        (`az devops login`) - used only for resolving Test Case titles to
        work item IDs via `az boards query`, exactly like import_ado.ps1.
      - A Personal Access Token with Test Plans (Read & Write) and Work
        Items (Read) scope, passed via -Pat, $env:ADO_PAT, or
        $env:AZURE_DEVOPS_EXT_PAT - or you'll be prompted for it. This is
        needed because the Test Plans/Points/Runs REST API isn't exposed by
        `az boards`, so this script calls it directly over HTTPS.

    Why test points are needed: Azure DevOps will accept a test run/result
    that isn't tied to a Test Point (e.g. for CI-published automated
    results), but such results do NOT show up under the Test Plan's Runs or
    against the Test Case's execution history - only "point-based" results
    do. So this script adds each referenced Test Case to the target plan's
    root suite (creating a Test Point) before creating the run.

    Only the plan's ROOT suite is used by default. If your plan organizes
    cases under child suites instead, pass -SuiteId to target one directly.

    Re-running is idempotent: test cases already in the suite are not
    re-added, and a Run Name that already exists under the selected plan is
    skipped rather than duplicated.

.PARAMETER Organization
    Azure DevOps organisation URL, e.g. https://dev.azure.com/your-org

.PARAMETER Project
    Azure DevOps project name - must already exist and already contain the
    Test Case work items created by import_ado.ps1.

.PARAMETER Pat
    Personal Access Token used for the raw REST calls (Test Plans/Points/
    Runs). Falls back to $env:ADO_PAT, then $env:AZURE_DEVOPS_EXT_PAT, then
    an interactive prompt.

.PARAMETER TestPlanId
    Optional. Skips the plan picker/confirmation and uses this plan ID
    directly (still requires the plan to exist).

.PARAMETER SuiteId
    Optional. Defaults to the selected plan's root suite.
#>
param(
    [Parameter(Mandatory = $true)][string]$Organization,
    [Parameter(Mandatory = $true)][string]$Project,
    [string]$Pat = $(if ($env:ADO_PAT) { $env:ADO_PAT } else { $env:AZURE_DEVOPS_EXT_PAT }),
    [string]$TestRunsCsv = "$PSScriptRoot/ADO_Import_TestRuns.csv",
    [string]$TestCasesCsv = "$PSScriptRoot/ADO_Import_TestCases_and_Requirements.csv",
    [int]$TestPlanId,
    [int]$SuiteId
)

$ErrorActionPreference = "Stop"
Write-Host "=== ADO test run import ===" -ForegroundColor Cyan
Write-Host "Organization: $Organization"
Write-Host "Project:      $Project"

if (-not $Pat) {
    $securePat = Read-Host "Enter your Azure DevOps PAT (Test Plans Read & Write, Work Items Read)" -AsSecureString
    $Pat = [Runtime.InteropServices.Marshal]::PtrToStringAuto([Runtime.InteropServices.Marshal]::SecureStringToBSTR($securePat))
}
if (-not $Pat) {
    Write-Error "No PAT provided - set -Pat, `$env:ADO_PAT, or `$env:AZURE_DEVOPS_EXT_PAT."
}

$authHeader = "Basic " + [Convert]::ToBase64String([Text.Encoding]::ASCII.GetBytes(":$Pat"))
$headers = @{ Authorization = $authHeader }
$projectEncoded = [uri]::EscapeDataString($Project)
$base = "$Organization/$projectEncoded/_apis"

function Invoke-Ado {
    <# Thin wrapper around Invoke-RestMethod: adds auth, serializes the
       body (as a JSON array when -BodyIsArray is set - required for the
       Results Add/Update endpoints, which reject a wrapped object), and
       surfaces ADO's error message instead of a raw HTTP exception. #>
    param(
        [Parameter(Mandatory = $true)][string]$Method,
        [Parameter(Mandatory = $true)][string]$Uri,
        $Body,
        [switch]$BodyIsArray
    )
    $callParams = @{ Method = $Method; Uri = $Uri; Headers = $headers; ContentType = "application/json" }
    if ($null -ne $Body) {
        if ($BodyIsArray) {
            # ConvertTo-Json -AsArray is unavailable in Windows PowerShell 5.1.
            $callParams["Body"] = (ConvertTo-Json -InputObject ([array]$Body) -Depth 10)
        } else {
            $callParams["Body"] = (ConvertTo-Json -InputObject $Body -Depth 10)
        }
    }
    try {
        return Invoke-RestMethod @callParams
    } catch {
        $detail = $_.ErrorDetails.Message
        if ($detail) {
            Write-Error "$Method $Uri failed:`n$detail"
        } else {
            throw
        }
    }
}

function Get-TestPlans {
    param([int]$PlanId)
    $routeParameters = @("project=$Project")
    if ($PlanId) { $routeParameters += "planId=$PlanId" }
    $json = & az devops invoke `
        --organization $Organization `
        --area testplan `
        --resource plans `
        --route-parameters $routeParameters `
        --api-version 7.1 `
        --output json 2>$null | Out-String
    if ($LASTEXITCODE -ne 0 -or -not $json.Trim()) {
        Write-Error "Azure CLI could not retrieve test plan data. Ensure 'az devops login' is configured for $Organization."
    }
    return ($json | ConvertFrom-Json)
}

# --- Step 1: List test plans, ask the user to pick one + confirm ---
if ($TestPlanId) {
    Write-Host "`nFetching test plan ID $TestPlanId in '$Project'..." -ForegroundColor Yellow
    $selectedPlan = Get-TestPlans -PlanId $TestPlanId
    if (-not $selectedPlan -or -not $selectedPlan.id -or -not $selectedPlan.name) {
        Write-Error "Test plan ID $TestPlanId was not found in '$Project'."
    }
} else {
    Write-Host "`nFetching test plans in '$Project'..." -ForegroundColor Yellow
    $plansResp = Get-TestPlans
    $planCandidates = if ($plansResp.value) { $plansResp.value } elseif ($plansResp.plans) { $plansResp.plans } else { $plansResp }
    $plans = @($planCandidates | Where-Object { $_.id -and $_.name })
    if ($plans.Count -eq 0) {
        $responseProperties = ($plansResp.PSObject.Properties.Name -join ", ")
        Write-Error "No readable test plans found in project '$Project'. Verify the PAT has Test Plans Read access and that a test plan exists. Response properties: $responseProperties. You can also pass -TestPlanId <id> to fetch a specific plan."
    }
    Write-Host "`nTest plans in '$Project':"
    for ($i = 0; $i -lt $plans.Count; $i++) {
        Write-Host "  $($i + 1) - $($plans[$i].name) (ID: $($plans[$i].id), state: $($plans[$i].state))"
    }
    do {
        $choice = (Read-Host "`nSelect a test plan [1-$($plans.Count)]").Trim()
    } while (-not ($choice -as [int]) -or [int]$choice -lt 1 -or [int]$choice -gt $plans.Count)
    $selectedPlan = $plans[[int]$choice - 1]
}

$planId = [int]$selectedPlan.id
$rootSuiteId = if ($SuiteId) { $SuiteId } else { [int]$selectedPlan.rootSuite.id }
Write-Host "`nSelected plan: '$($selectedPlan.name)' (ID: $planId), suite: $rootSuiteId" -ForegroundColor Cyan

$confirm = (Read-Host "Import the dummy test runs into this plan? [Y/N]").Trim()
if ($confirm -notin @("y", "Y", "yes", "Yes")) {
    Write-Host "Aborted - no changes made." -ForegroundColor Yellow
    exit 0
}

# --- Step 2: Resolve each External ID referenced in the runs CSV to a
# real Test Case work item ID (via its Title, same lookup import_ado.ps1
# uses) ---
$allTcRows = Import-Csv $TestCasesCsv | Where-Object { $_.'Work Item Type' -eq 'Test Case' }
$titleByExternalId = @{}
foreach ($t in $allTcRows) { $titleByExternalId[$t.'External ID'] = $t.Title }

$runRows = Import-Csv $TestRunsCsv
$externalIds = @($runRows.'External ID' | Select-Object -Unique)

Write-Host "`nStep 1: Resolving $($externalIds.Count) test case(s) to work item IDs" -ForegroundColor Yellow
$workItemIdByExternalId = @{}
foreach ($extId in $externalIds) {
    $title = $titleByExternalId[$extId]
    if (-not $title) {
        Write-Warning "No Title found for $extId in $TestCasesCsv - skipping."
        continue
    }
    $escapedTitle = $title.Replace("'", "''")
    $wiql = "SELECT [System.Id] FROM WorkItems WHERE [System.TeamProject] = '$Project' AND [System.Title] = '$escapedTitle'"
    $matches = az boards query --wiql $wiql --org $Organization --output json | ConvertFrom-Json
    if ($matches -and $matches.Count -gt 0) {
        $workItemIdByExternalId[$extId] = [int]$matches[0].id
        Write-Host "[found]  $extId -> work item $($matches[0].id)"
    } else {
        Write-Warning "$extId ('$title') not found in ADO - run import_ado.ps1 first. Skipping."
    }
}

# --- Step 3: Make sure every resolved test case is a Test Point in the
# target suite (add any that are missing) ---
Write-Host "`nStep 2: Ensuring test cases are in suite $rootSuiteId" -ForegroundColor Yellow
$existingPoints = Invoke-Ado -Method GET -Uri "$base/test/Plans/$planId/Suites/$rootSuiteId/points?api-version=7.1"
$existingIds = @($existingPoints.value | ForEach-Object { [int]$_.testCase.id })
$idsToAdd = @($workItemIdByExternalId.Values | Select-Object -Unique | Where-Object { $_ -notin $existingIds })
if ($idsToAdd.Count -gt 0) {
    $testCaseBody = @($idsToAdd | ForEach-Object {
        @{ workItem = @{ id = [int]$_ } }
    })
    $addResponse = Invoke-Ado -Method POST -Uri "$base/testplan/Plans/$planId/Suites/$rootSuiteId/TestCase?api-version=7.1-preview.2" -Body $testCaseBody -BodyIsArray
    Write-Host "[link]   Add request returned $(@($addResponse.value).Count) item(s)"
    $verifyPoints = Invoke-Ado -Method GET -Uri "$base/test/Plans/$planId/Suites/$rootSuiteId/points?api-version=7.1"
    $verifiedIds = @($verifyPoints.value | ForEach-Object { [int]$_.testCase.id })
    $missingIds = @($idsToAdd | Where-Object { $_ -notin $verifiedIds })
    if ($missingIds.Count -gt 0) {
        Write-Error "Azure DevOps did not create test points for work item IDs: $($missingIds -join ', '). Verify the test cases are eligible for this suite and the PAT has Test Plans write permission."
    }
    Write-Host "[link]   Added $($idsToAdd.Count) test case(s) to the suite"
} else {
    Write-Host "[skip]   All referenced test cases already in the suite"
}

# --- Step 4: Get the Test Point ID for each test case (assumes the
# default single configuration - first point returned) ---
$pointIdByExternalId = @{}
$allPoints = Invoke-Ado -Method GET -Uri "$base/test/Plans/$planId/Suites/$rootSuiteId/points?api-version=7.1"
$pointByWorkItemId = @{}
foreach ($point in @($allPoints.value)) {
    $pointByWorkItemId[[int]$point.testCase.id] = [int]$point.id
}
foreach ($extId in $workItemIdByExternalId.Keys) {
    $wiId = $workItemIdByExternalId[$extId]
    if ($pointByWorkItemId.ContainsKey($wiId)) {
        $pointIdByExternalId[$extId] = $pointByWorkItemId[$wiId]
    } else {
        Write-Warning "No test point resolved for $extId (work item $wiId) - its rows will be skipped."
    }
}

# --- Step 5: One Test Run per unique "Run Name" in the CSV ---
Write-Host "`nStep 3: Creating test runs from $TestRunsCsv" -ForegroundColor Yellow
$existingRuns = Invoke-Ado -Method GET -Uri "$base/test/runs?planId=$planId&api-version=7.1"
$existingRunNames = @($existingRuns.value | ForEach-Object { $_.name })

$runGroups = $runRows | Group-Object 'Run Name'
$createdRunCount = 0
foreach ($group in $runGroups) {
    $runName = $group.Name
    if ($existingRunNames -contains $runName) {
        Write-Host "[skip]   Test run '$runName' already exists in this plan"
        continue
    }

    $rowsByPointId = @{}
    $pointIds = @()
    foreach ($row in $group.Group) {
        $extId = $row.'External ID'
        if (-not $pointIdByExternalId.ContainsKey($extId)) { continue }
        $pid = $pointIdByExternalId[$extId]
        $pointIds += $pid
        $rowsByPointId[$pid] = $row
    }
    if ($pointIds.Count -eq 0) {
        Write-Warning "Skipping run '$runName' - no resolvable test points."
        continue
    }

    $runDate = $group.Group[0].'Run Date'
    $runDateIso = "$($runDate)T09:00:00Z"

    Write-Host "[create] Test run '$runName' ($($pointIds.Count) test case(s), $runDate)"
    $newRun = Invoke-Ado -Method POST -Uri "$base/test/runs?api-version=7.1" -Body @{
        name        = $runName
        plan        = @{ id = "$planId" }
        pointIds    = $pointIds
        startedDate = $runDateIso
    }
    $runId = $newRun.id

    $resultsResp = Invoke-Ado -Method GET -Uri "$base/test/Runs/$runId/results?api-version=7.1"
    $patchBody = @()
    foreach ($result in $resultsResp.value) {
        $ptId = [int]$result.testPoint.id
        if (-not $rowsByPointId.ContainsKey($ptId)) { continue }
        $row = $rowsByPointId[$ptId]
        $patchBody += @{
            id            = $result.id
            state         = "Completed"
            outcome       = $row.Outcome
            comment       = $row.Comment
            startedDate   = $runDateIso
            completedDate = $runDateIso
        }
    }
    Invoke-Ado -Method PATCH -Uri "$base/test/Runs/$runId/results?api-version=7.1" -Body $patchBody -BodyIsArray | Out-Null

    try {
        Invoke-Ado -Method PATCH -Uri "$base/test/runs/$runId?api-version=7.1" -Body @{
            state         = "Completed"
            completedDate = $runDateIso
        } | Out-Null
    } catch {
        Write-Warning "Run '$runName' (ID $runId) results were recorded, but marking the run Completed failed: $_"
    }

    Write-Host "         -> run ID $runId, $($patchBody.Count) result(s) recorded" -ForegroundColor Green
    $createdRunCount++
}

Write-Host "`n=== Done: $createdRunCount test run(s) created in plan '$($selectedPlan.name)' ===" -ForegroundColor Green