# Argus demo data - ADO import package

Everything here loads the sample dataset (14 requirements, 14 test cases, 18
bugs - deliberately messy: duplicates, a stale item, a missing-field item, a
resolved-without-reason item, a mismatched area path, etc.) into a real
Azure DevOps project so you can run Argus against it end-to-end.

## Files

| File | What it is |
|---|---|
| `ADO_Import_TestCases_and_Requirements.csv` | 14 User Story rows + 14 Test Case rows |
| `ADO_Import_Bugs.csv` | 18 Bug rows |
| `import_ado.ps1` | Azure CLI script that creates all 46 work items and wires the links Argus's flows expect |

## 1. Create an Azure DevOps project

Any empty project works. Note its name and your org URL
(`https://dev.azure.com/<org>`).

## 2. Set up the 5 custom fields (manual, one-time)

These aren't standard ADO fields, so they need to be added to the process
your project uses (Organization Settings -> Process -> your process ->
[Bug or Test Case] -> New Field). **This only works on an Inherited
process** - if your project uses Basic/Agile/Scrum/CMMI directly, first
create an Inherited process from it (Organization Settings -> Process ->
your system process -> "..." -> Create inherited process) and switch your
project to use it.

| Field label (your choice) | Reference name (must match exactly) | Type | On work item type |
|---|---|---|---|
| SAP Transaction | `Custom.SAPTransaction` | Text (single line) | Bug |
| SAP Message | `Custom.SAPMessage` | Text (single line) | Bug |
| Transport ID | `Custom.TransportID` | Text (single line) | Bug |
| Automation Status | `Custom.AutomationStatus` | Text (single line) or Picklist (`Automated`/`Not Automated`/`In Progress`) | Test Case |
| Tosca Test Case ID | `Custom.ToscaTestCaseId` | Text (single line) | Test Case |

The **reference name** column is what has to match `config.yaml`'s
`ado.sap_transaction_field` etc. exactly - ADO auto-generates a reference
name from the label you type (usually `Custom.<LabelWithNoSpaces>`), but
always check the actual generated value in the field's settings page rather
than assuming.

## 3. Run the import script

```powershell
az extension add --name azure-devops
az devops login --organization https://dev.azure.com/<your-org>
   # paste your PAT when prompted - same one as ADO_PAT in Argus's .env

./import_ado.ps1 -Organization "https://dev.azure.com/<your-org>" -Project "<your-project>"
```

Run it with **PowerShell 7.3+** (`pwsh`), not Windows PowerShell 5.1 - older
versions have known issues passing values with embedded spaces/commas/quotes
(several bug Titles and Repro Steps here have both) through to a native
command like `az.exe`, and rows can come through mangled.

If you changed any of the 5 custom field reference names from the defaults
above, pass them too, e.g. `-SapTransactionField "Custom.SAP_Txn"`.

The script prints one `[create]`/`[link]` line per work item/link as it
goes (46 creates + ~50 links). Takes a minute or two.

### If `--bypass-rules` fails with a permission error

The script uses `--bypass-rules` on every create so that the CSV's
`Created Date`/`Changed Date` values (deliberately a week-plus old, to make
the staleness/ageing demos fire) actually stick instead of being overwritten
with the real import time. This needs "Bypass rules on work item updates"
permission. If you don't have it and can't grant it, drop `--bypass-rules`
from the script - the import still works, just every bug will show as
freshly created, so R6 (staleness, Flow 4) and defect-ageing alerts
(Flow 5) won't have anything to flag. Everything else in the demo is
unaffected.

## 4. Point Argus at it

Nothing else to configure - `config.yaml`'s `ado.organization` and the 5
field names, plus `.env`'s `ADO_PAT`, are all Argus needs. Run
`python main.py`, pick the project you just created when prompted, and any
of options 1/3/4/5.

## What the demo data is designed to surface

So you know what to expect rather than wondering if something's broken:

- **Flow 1 (Triage)**: BUG-1002/BUG-1003 share an exact SAP key (VA02/V1
  249/transport HZDK900184) - exact duplicate cluster. BUG-1005/BUG-1017
  are marked `Duplicate Of` explicitly. BUG-1011/BUG-1012 are missing
  fields, so they're candidates for the LLM's routing suggestions.
- **Flow 4 (Validation)**: BUG-1011 fails R1 (missing Severity/Area
  Path/Assigned To). BUG-1013 is Resolved with no Resolved Reason -> R4.
  BUG-1015 is filed under `SAP-Project\FI` but its linked test case
  (TC-SD-0034) is under SD -> R7. BUG-1010/BUG-1014-ish items with old
  `Changed Date` -> R6. BUG-1010's linked test case (TC-MM-0024) passed the
  last 2 runs in `Detailed_execution_results.csv` while the bug is still
  Active -> R5.
- **Flow 5 (SLA monitoring)**: `Environment_Status_Log.csv` has a 480-minute
  DEV-310 outage and a 45-minute QAS-320 outage, both over the 30-minute
  threshold. `Run_trend.csv` shows pass rate dropping 82.5% -> 71.8% across
  runs - both the floor and drop-alert thresholds fire.
- **Flow 2/3**: driven entirely by `external_data/input/` (JUnit XML,
  detailed results, run trend) - already in place, no ADO dependency, ready
  to run as-is.
