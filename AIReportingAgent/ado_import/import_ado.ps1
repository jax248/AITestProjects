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
      2. Creates every Test Case row, setting Automation Status and the
         Tosca Test Case ID custom field, and links it to its Requirement
         via a "Tests" relation (System.LinkTypes.TestedBy family).
      3. Creates every Bug row, setting Severity/Area Path/SAP custom fields,
         and links it to: its Test Case via "Related", its Requirement via
         "Parent" (Hierarchy), and (where "Duplicate Of" is set) the bug
         it duplicates via "Duplicate".

    This script does NOT create the 5 custom fields themselves - reliably
    scripting field creation via CLI varies by process template (and Basic/
    Agile/Scrum templates can't be customised at all without switching to an
    Inherited process), so it's too fragile to automate safely here. Create
    the 5 fields manually first - see README.md "Set up the 5 custom fields"
    - or this script will fail on the first work item that sets one.

    Link types are deliberately NOT all "Tests"/"TestedBy" - see the comment
    block in agents/ado_actions_agent.py's _extract_linked_id() for why reusing
    one link-type family for both Bug<->TestCase and TestCase<->Requirement
    would make Argus's extraction ambiguous.

.NOTES
    Requires: Azure CLI with the `azure-devops` extension.
      az extension add --name azure-devops
      az devops configure --defaults organization=<org-url> project=<project>
      az devops login   (paste your PAT when prompted - the same one in .env)

    Custom field reference names below MUST match config.yaml exactly, or
    Argus will read None for all of them. Defaults here match config.yaml's
    defaults - if you changed config.yaml, change the parameters below too.

    --bypass-rules is used on every `az boards work-item create` call so that
    System.CreatedDate/System.ChangedDate from the CSV actually stick - ADO's
    rule engine normally overwrites those with real server time on create,
    which would flatten the CSV's deliberately-aged dates and make the R6
    staleness (Flow 4) and defect-ageing (Flow 5) demos show nothing. Needs
    "Bypass rules on work item updates" permission on your account/PAT - if
    you get a permission error here, either grant that permission or drop
    --bypass-rules and accept that ageing/staleness alerts won't fire on
    freshly-imported data (everything will look "just created").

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
    [string]$SapTransactionField = "Custom.SAPTransaction",
    [string]$SapMessageField = "Custom.SAPMessage",
    [string]$SapTransportField = "Custom.TransportID",
    [string]$AutomationStatusField = "Custom.AutomationStatus",
    [string]$ToscaTcidField = "Custom.ToscaTestCaseId"
)

$ErrorActionPreference = "Stop"
Write-Host "=== Argus ADO demo data import ===" -ForegroundColor Cyan
Write-Host "Organization: $Organization"
Write-Host "Project:      $Project"

# External ID (e.g. "REQ-FI-104", "TC-SD-0032", "BUG-1002") -> real ADO work item ID
$idMap = @{}

function New-Wi {
    param([string]$Type, [hashtable]$Fields, [string]$ExternalId)
    $fieldArgs = @()
    foreach ($key in $Fields.Keys) {
        $val = $Fields[$key]
        if ($null -ne $val -and $val -ne "") {
            $fieldArgs += "$key=$val"
        }
    }
    $title = $Fields["System.Title"]
    Write-Host "[create] $Type ($ExternalId): $title"
    $result = az boards work-item create `
        --type $Type `
        --title $title `
        --org $Organization `
        --project $Project `
        --fields $fieldArgs `
        --bypass-rules `
        --output json | ConvertFrom-Json
    $idMap[$ExternalId] = $result.id
    return $result.id
}

function Add-Link {
    param([string]$SourceExternalId, [string]$TargetExternalId, [string]$RelationType)
    $sourceId = $idMap[$SourceExternalId]
    $targetId = $idMap[$TargetExternalId]
    if (-not $sourceId -or -not $targetId) {
        Write-Warning "Skipping link $SourceExternalId -> $TargetExternalId ($RelationType): one side wasn't created (check the CSV row exists)."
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
Write-Host "`nStep 1: Requirements from $RequirementsAndTestCasesCsv" -ForegroundColor Yellow
$allTcRows = Import-Csv $RequirementsAndTestCasesCsv
$requirementRows = $allTcRows | Where-Object { $_.'Work Item Type' -eq 'User Story' }
foreach ($r in $requirementRows) {
    New-Wi -Type "User Story" -ExternalId $r.'External ID' -Fields @{
        "System.Title"        = $r.Title
        "System.State"        = $r.State
        "System.AreaPath"     = $r.'Area Path'
        "System.IterationPath" = $r.'Iteration Path'
        "System.Tags"         = $r.Tags
    }
}

# --- Step 2: Test Cases, then link each to its Requirement ---
Write-Host "`nStep 2: Test Cases from $RequirementsAndTestCasesCsv" -ForegroundColor Yellow
$testCaseRows = $allTcRows | Where-Object { $_.'Work Item Type' -eq 'Test Case' }
foreach ($t in $testCaseRows) {
    New-Wi -Type "Test Case" -ExternalId $t.'External ID' -Fields @{
        "System.Title"          = $t.Title
        "System.State"          = $t.State
        "System.AreaPath"       = $t.'Area Path'
        "System.IterationPath"  = $t.'Iteration Path'
        "System.Tags"           = $t.Tags
        $AutomationStatusField  = $t.'Automation Status'
        $ToscaTcidField         = $t.'Tosca Test Case ID'
    }
}
foreach ($t in $testCaseRows) {
    if ($t.'Linked Requirement') {
        Add-Link -SourceExternalId $t.'External ID' -TargetExternalId $t.'Linked Requirement' -RelationType "Tests"
    }
}

# --- Step 3: Bugs, then link each to Test Case / Requirement / Duplicate ---
Write-Host "`nStep 3: Bugs from $BugsCsv" -ForegroundColor Yellow
$bugRows = Import-Csv $BugsCsv
foreach ($b in $bugRows) {
    New-Wi -Type "Bug" -ExternalId $b.'External ID' -Fields @{
        "System.Title"               = $b.Title
        "System.State"               = $b.State
        "Microsoft.VSTS.Common.Severity" = $b.Severity
        "System.AreaPath"            = $b.'Area Path'
        "System.IterationPath"       = $b.'Iteration Path'
        "System.Tags"                = $b.Tags
        "Microsoft.VSTS.TCM.ReproSteps" = $b.'Repro Steps'
        "Microsoft.VSTS.Common.ResolvedReason" = $b.'Resolved Reason'
        "System.CreatedDate"         = $b.'Created Date'
        "System.ChangedDate"         = $b.'Changed Date'
        $SapTransactionField         = $b.'SAP Transaction'
        $SapMessageField             = $b.'SAP Message'
        $SapTransportField           = $b.'Transport ID'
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

Write-Host "`n=== Done: $($idMap.Count) work items created ===" -ForegroundColor Green
Write-Host "If any System.CreatedDate/ChangedDate values didn't stick, your account/PAT"
Write-Host "likely lacks 'Bypass rules on work item updates' permission - see the"
Write-Host "--bypass-rules note at the top of this script. Without it, ageing/staleness"
Write-Host "alerts (R6, Flow 5) won't fire since every item will look freshly created."
