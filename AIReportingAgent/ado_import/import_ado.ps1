<#
.SYNOPSIS
    Loads the Argus demo dataset (requirements, test cases, bugs) into a real
    Azure DevOps project via `az boards`, and wires the work item links that
    agents/ado_actions_agent.py expects (see its _extract_linked_id() for the
    exact link-type reasoning).

.DESCRIPTION
    Reads ADO_Import_TestCases_and_Requirements.csv and ADO_Import_Bugs.csv
    (both in this folder) and, in order:
      1. Creates every User Story (Requirement) row.
      2. Creates every Test Case row - Automation Status and Tosca Test Case
         ID are folded into System.Tags as "automation:...;tosca-tcid:..."
         tokens (see Merge-Tags below), not real custom fields - and links
         it to its Requirement via a "Tests" relation
         (System.LinkTypes.TestedBy family).
      3. Creates every Bug row - SAP Transaction/Message/Transport ID are
         likewise folded into System.Tags as "sap-txn:...;sap-msg:...;
         transport:..." tokens - and links it to: its Test Case via
         "Related", its Requirement via "Parent" (Hierarchy), and (where
         "Duplicate Of" is set) the bug it duplicates via "Duplicate".

    No ADO process customisation needed - this script uses only standard
    fields (System.Tags for the 5 SAP/automation/tosca values, standard
    Bug/Test Case/User Story fields for everything else). If you'd rather use
    real typed custom fields instead of tags, add them to your process first
    (Inherited process required) and edit the Merge-Tags calls below to set
    discrete field args instead - but the tag convention needs no ADO admin
    work at all, which is the point.

    Link types are deliberately NOT all "Tests"/"TestedBy" - see the comment
    block in agents/ado_actions_agent.py's _extract_linked_id() for why reusing
    one link-type family for both Bug<->TestCase and TestCase<->Requirement
    would make Argus's extraction ambiguous.

.NOTES
    Requires: Azure CLI with the `azure-devops` extension.
      az extension add --name azure-devops
      az devops configure --defaults organization=<org-url> project=<project>
      az devops login   (paste your PAT when prompted - the same one in .env)

    The tag prefixes below (sap-txn:, sap-msg:, transport:, automation:,
    tosca-tcid:) MUST match TAG_PREFIXES in agents/ado_actions_agent.py
    exactly, or Argus will read None for all of them. They match by default -
    only edit both places together if you want different prefixes.

    The current Azure DevOps CLI does not expose the REST API's bypass-rules
    option on `az boards work-item create`, so server-managed CreatedDate and
    ChangedDate values may be set to the import time. The import still works;
    ageing/staleness demos that depend on those dates may not fire.

    Use PowerShell 7.3+ (pwsh), not Windows PowerShell 5.1 - older versions
    have known issues passing array arguments with embedded spaces/commas/
    quotes (several Titles and Repro Steps values below have both) through to
    a native command like az.exe, and rows can come through mangled. If a
    row's Title/Repro Steps looks truncated or split into extra fields in
    ADO after import, that's this - re-run with pwsh 7.3+.

.PARAMETER Organization
    Azure DevOps organisation URL, e.g. https://dev.azure.com/your-org

.PARAMETER Project
    Azure DevOps project name - must already exist (this script does not
    create projects, only work items inside one).
#>
param(
    [Parameter(Mandatory = $true)][string]$Organization,
    [Parameter(Mandatory = $true)][string]$Project,
    [string]$RequirementsAndTestCasesCsv = "$PSScriptRoot/ADO_Import_TestCases_and_Requirements.csv",
    [string]$BugsCsv = "$PSScriptRoot/ADO_Import_Bugs.csv",
    [ValidateSet("UserStories", "TestCases", "Bugs", "All")]
    [string]$ImportType
)

$ErrorActionPreference = "Stop"
Write-Host "=== Argus ADO demo data import ===" -ForegroundColor Cyan
Write-Host "Organization: $Organization"
Write-Host "Project:      $Project"

if (-not $ImportType) {
    Write-Host "`nSelect data to import:"
    Write-Host "  1 - User Stories"
    Write-Host "  2 - Test Cases"
    Write-Host "  3 - Bugs"
    Write-Host "  4 - Import All"
    do {
        $choice = (Read-Host "Choice [1-4]").Trim()
    } while ($choice -notin @("1", "2", "3", "4"))
    $ImportType = switch ($choice) {
        "1" { "UserStories" }
        "2" { "TestCases" }
        "3" { "Bugs" }
        "4" { "All" }
    }
}

function Should-Import {
    param([string]$Kind)
    return $ImportType -eq "All" -or $ImportType -eq $Kind
}

function Get-ImportPath {
    param([string]$CsvPath)
    return $Project
}

# External ID (e.g. "REQ-FI-104", "TC-SD-0032", "BUG-1002") -> real ADO work item ID
$idMap = @{}
$titleMap = @{}
$createdMap = @{}

function Merge-Tags {
    <# Appends "prefix:value" tokens onto an existing semicolon-separated
       Tags string, skipping any blank values. Must match TAG_PREFIXES in
       agents/ado_actions_agent.py - see .NOTES above. #>
    param([string]$BaseTags, [hashtable]$Tokens)
    $parts = @()
    if ($BaseTags) { $parts += $BaseTags }
    foreach ($prefix in $Tokens.Keys) {
        $value = $Tokens[$prefix]
        if ($value -and $value -ne "-") {
            $parts += "$prefix$value"
        }
    }
    return ($parts -join ";")
}

function New-Wi {
    param([string]$Type, [hashtable]$Fields, [string]$ExternalId)
    $title = $Fields["System.Title"]
    $existingId = Resolve-ExistingId $title
    if ($existingId) {
        Write-Host "[skip]   $Type ($ExternalId) already exists with ID $existingId"
        $idMap[$ExternalId] = $existingId
        $createdMap[$ExternalId] = $false
        return $existingId
    }
    $fieldArgs = @()
    foreach ($key in $Fields.Keys) {
        if ($key -eq "System.Title") { continue }
        $val = $Fields[$key]
        if ($null -ne $val -and $val -ne "") {
            $fieldArgs += "$key=$val"
        }
    }
    Write-Host "[create] $Type ($ExternalId): $title"
    $result = az boards work-item create `
        --type $Type `
        --title $title `
        --org $Organization `
        --project $Project `
        --fields $fieldArgs `
        --output json | ConvertFrom-Json
    $idMap[$ExternalId] = $result.id
    $titleMap[$title] = $result.id
    $createdMap[$ExternalId] = $true
    return $result.id
}

function Resolve-ExistingId {
    param([string]$Title)
    if (-not $Title) { return $null }
    if ($titleMap.ContainsKey($Title)) { return $titleMap[$Title] }
    $escapedTitle = $Title.Replace("'", "''")
    $wiql = "SELECT [System.Id] FROM WorkItems WHERE [System.TeamProject] = '$Project' AND [System.Title] = '$escapedTitle'"
    $matches = az boards query --wiql $wiql --org $Organization --output json | ConvertFrom-Json
    if ($matches -and $matches.Count -gt 0) {
        $titleMap[$Title] = $matches[0].id
        return $matches[0].id
    }
    return $null
}

function Set-BugState {
    param([int]$Id, [string]$State, [string]$ResolvedReason)
    if (-not $Id) { return }
    if ($State -eq "Active") {
        az boards work-item update --id $Id --state Active --org $Organization --output none
    } elseif ($State -eq "Resolved") {
        az boards work-item update --id $Id --state Active --org $Organization --output none
        az boards work-item update --id $Id --state Resolved --org $Organization --output none
    } elseif ($State -eq "Closed") {
        az boards work-item update --id $Id --state Active --org $Organization --output none
        az boards work-item update --id $Id --state Resolved --org $Organization --output none
        az boards work-item update --id $Id --state Closed --org $Organization --output none
    }
    if ($ResolvedReason -and $State -in @("Resolved", "Closed")) {
        az boards work-item update --id $Id --fields "Microsoft.VSTS.Common.ResolvedReason=$ResolvedReason" --org $Organization --output none
    }
}

function Add-Link {
    param([string]$SourceExternalId, [string]$TargetExternalId, [string]$RelationType)
    $sourceId = $idMap[$SourceExternalId]
    $targetId = $idMap[$TargetExternalId]
    if (-not $targetId) {
        $targetRow = $allRowsByExternalId[$TargetExternalId]
        if ($targetRow) { $targetId = Resolve-ExistingId $targetRow.Title }
    }
    if (-not $sourceId -or -not $targetId) {
        Write-Warning "Skipping link $SourceExternalId -> $TargetExternalId ($RelationType): one side wasn't created (check the CSV row exists)."
        return
    }
    $sourceWorkItem = az boards work-item show --id $sourceId --expand relations --org $Organization --output json | ConvertFrom-Json
    $targetUrlSuffix = "/$targetId"
    $linkExists = @($sourceWorkItem.relations) | Where-Object {
        $relation = $_
        $sameTarget = $relation.url.EndsWith($targetUrlSuffix)
        $sameType = switch ($RelationType) {
            "Related" { $relation.rel -eq "System.LinkTypes.Related" }
            "Tests" { $relation.rel -like "*TestedBy*" }
            "Parent" { $relation.rel -like "*Hierarchy*" }
            "Duplicate" { $relation.rel -like "*Duplicate*" }
            default { $relation.rel -eq $RelationType }
        }
        $sameTarget -and $sameType
    }
    if ($linkExists) {
        Write-Host "[skip]   Link already exists: $SourceExternalId --($RelationType)--> $TargetExternalId"
        return
    }
    Write-Host "[link]   $SourceExternalId --($RelationType)--> $TargetExternalId"
    az boards work-item relation add `
        --id $sourceId `
        --relation-type $RelationType `
        --target-id $targetId `
        --org $Organization | Out-Null
}

# --- Step 1: Requirements (User Story rows) ---
$allTcRows = Import-Csv $RequirementsAndTestCasesCsv
$allRowsByExternalId = @{}
foreach ($row in $allTcRows) { $allRowsByExternalId[$row.'External ID'] = $row }
$requirementRows = $allTcRows | Where-Object { $_.'Work Item Type' -eq 'User Story' }
if (Should-Import "UserStories") {
    Write-Host "`nStep 1: Requirements from $RequirementsAndTestCasesCsv" -ForegroundColor Yellow
    foreach ($r in $requirementRows) {
        New-Wi -Type "User Story" -ExternalId $r.'External ID' -Fields @{
            "System.Title"        = $r.Title
            "System.State"        = $r.State
            "System.AreaPath"     = Get-ImportPath $r.'Area Path'
            "System.IterationPath" = Get-ImportPath $r.'Iteration Path'
            "System.Tags"         = $r.Tags
        }
    }
}

# --- Step 2: Test Cases (Automation Status + Tosca Test Case ID folded into
# Tags), then link each to its Requirement ---
$testCaseRows = $allTcRows | Where-Object { $_.'Work Item Type' -eq 'Test Case' }
if (Should-Import "TestCases") {
    Write-Host "`nStep 2: Test Cases from $RequirementsAndTestCasesCsv" -ForegroundColor Yellow
    foreach ($t in $testCaseRows) {
        $tags = Merge-Tags -BaseTags $t.Tags -Tokens @{
            "automation:"  = $t.'Automation Status'
            "tosca-tcid:"  = $t.'Tosca Test Case ID'
        }
        New-Wi -Type "Test Case" -ExternalId $t.'External ID' -Fields @{
            "System.Title"          = $t.Title
            "System.State"          = $t.State
            "System.AreaPath"       = Get-ImportPath $t.'Area Path'
            "System.IterationPath"  = Get-ImportPath $t.'Iteration Path'
            "System.Tags"           = $tags
        }
    }
    if ($ImportType -eq "All") {
        foreach ($t in $testCaseRows) {
            if ($t.'Linked Requirement') {
                Add-Link -SourceExternalId $t.'External ID' -TargetExternalId $t.'Linked Requirement' -RelationType "Tests"
            }
        }
    }
}

# --- Step 3: Bugs (SAP Transaction/Message/Transport ID folded into Tags),
# then link each to Test Case / Requirement / Duplicate ---
$bugRows = Import-Csv $BugsCsv
foreach ($row in $bugRows) { $allRowsByExternalId[$row.'External ID'] = $row }
if (Should-Import "Bugs") {
    Write-Host "`nStep 3: Bugs from $BugsCsv" -ForegroundColor Yellow
    foreach ($b in $bugRows) {
        $tags = Merge-Tags -BaseTags $b.Tags -Tokens @{
            "sap-txn:"   = $b.'SAP Transaction'
            "sap-msg:"   = $b.'SAP Message'
            "transport:" = $b.'Transport ID'
        }
        New-Wi -Type "Bug" -ExternalId $b.'External ID' -Fields @{
            "System.Title"               = $b.Title
            "System.State"               = "New"
            "Microsoft.VSTS.Common.Severity" = $b.Severity
            "System.AreaPath"            = Get-ImportPath $b.'Area Path'
            "System.IterationPath"       = Get-ImportPath $b.'Iteration Path'
            "System.Tags"                = $tags
            "Microsoft.VSTS.TCM.ReproSteps" = $b.'Repro Steps'
            "System.CreatedDate"         = $b.'Created Date'
            "System.ChangedDate"          = $b.'Changed Date'
        }
        if ($createdMap[$b.'External ID']) {
            Set-BugState -Id $idMap[$b.'External ID'] -State $b.State -ResolvedReason $b.'Resolved Reason'
        }
    }
    foreach ($b in $bugRows) {
            if ($b.'Linked Test Case') {
                Add-Link -SourceExternalId $b.'External ID' -TargetExternalId $b.'Linked Test Case' -RelationType "Related"
            }
            if ($b.'Linked Requirement') {
                Add-Link -SourceExternalId $b.'External ID' -TargetExternalId $b.'Linked Requirement' -RelationType "Parent"
            }
            if ($b.'Duplicate Of') {
                Add-Link -SourceExternalId $b.'External ID' -TargetExternalId $b.'Duplicate Of' -RelationType "Duplicate"
            }
    }
}

Write-Host "`n=== Done: $($idMap.Count) work items created ===" -ForegroundColor Green
Write-Host "Azure DevOps may set CreatedDate/ChangedDate to the import time;"
Write-Host "ageing/staleness alerts may therefore not fire on imported items."