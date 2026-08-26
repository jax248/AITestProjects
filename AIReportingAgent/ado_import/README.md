# Demo data - ADO import package

Everything here loads the sample dataset (14 requirements, 14 test cases, 18
bugs - deliberately messy: duplicates, a stale item, a missing-field item, a
resolved-without-reason item, a mismatched area path, etc.) into a real
Azure DevOps project so you can run against it end-to-end.

**No ADO process customisation needed.** SAP Transaction, SAP Message,
Transport ID, Automation Status, and Tosca Test Case ID are encoded as
`prefix:value` tokens in the standard `System.Tags` field rather than real
custom fields - so there's no Inherited-process detour, no field creation,
nothing to set up on the ADO side at all beyond having a project.

## Files

| File | What it is |
|---|---|
| `ADO_Import_TestCases_and_Requirements.csv` | 14 User Story rows + 14 Test Case rows |
| `ADO_Import_Bugs.csv` | 18 Bug rows |
| `import_ado.ps1` | Azure CLI script that creates all 46 work items, folds the 5 values into each item's Tags, and wires the links flows expect |
| `ADO_Import_TestRuns.csv` | 3 dummy test runs (42 result rows) across the 14 test cases |
| `import_test_runs.ps1` | Imports those test runs into an *existing* ADO Test Plan via the Test REST API |

## 1. Create an Azure DevOps project

Any empty project works, on whatever process template it defaults to
(Basic/Agile/Scrum/CMMI/Inherited - doesn't matter, since nothing here
touches process customisation). Note its name and your org URL
(`https://dev.azure.com/<org>`).

## 2. The tag convention

Each CSV still has separate `SAP Transaction` / `SAP Message` / `Transport
ID` / `Automation Status` / `Tosca Test Case ID` columns for readability -
`import_ado.ps1` merges them into each work item's `System.Tags` at import
time, alongside whatever ordinary tags are already there (`regression`,
`flaky`, etc.):

| CSV column | Tag token | On |
|---|---|---|
| SAP Transaction | `sap-txn:VA02` | Bug |
| SAP Message | `sap-msg:V1 249` | Bug |
| Transport ID | `transport:HZDK900184` | Bug |
| Automation Status | `automation:Automated` | Test Case |
| Tosca Test Case ID | `tosca-tcid:TC-SD-0032` | Test Case |

So a bug ends up with e.g. `Tags = "pricing;zpr0;sap-txn:VA02;sap-msg:V1
249;transport:HZDK900184"`. parses these back out on read - see
`TAG_PREFIXES` and `_parse_tag()` near the top of
`agents/ado_actions_agent.py`. If you ever want to change a prefix, change
it in both places (this script and that file) - they have to agree.

If you'd rather use real typed custom fields instead of tags (e.g. so
SAP Transaction shows up as its own filterable column in ADO queries), that
still works - just add the 5 fields to an Inherited process as before, edit
`import_ado.ps1`'s two `Merge-Tags` calls to set discrete field args
instead, and add the field names back to `TAG_PREFIXES`'/parsing logic in
`ado_actions_agent.py`. Not covered step-by-step here since the whole point
of the tag approach was avoiding that setup.

## 3. Run the import script

```powershell
az extension add --name azure-devops
az devops login --organization https://dev.azure.com/<your-org>
   # paste your PAT when prompted - same one as ADO_PAT in .env

./import_ado.ps1 -Organization "https://dev.azure.com/<your-org>" -Project "<your-project>"
```

When started without `-ImportType`, the script displays a menu:
`1` User Stories, `2` Test Cases, `3` Bugs, or `4` Import All. To skip the
menu, use `-ImportType UserStories`, `-ImportType TestCases`,
`-ImportType Bugs`, or `-ImportType All`. Links are created when using
`Import All`. A Bugs-only run also attempts to link to work items already in
the project by matching their CSV titles.

Before adding a relation, the script checks the source work item and skips the
link when the same target and relation already exist. This makes reruns
idempotent for both work items and links. Existing duplicate links are not
removed automatically.

Bugs are created in the project's initial `New` state, then transitioned
through the workflow to the CSV state (`Active`, `Resolved`, or `Closed`) after
creation. `Resolved Reason` is applied only after reaching `Resolved` or
`Closed`, avoiding Azure DevOps validation errors. Before creating any work
item, the script checks for an existing item with the same title and skips it,
so reruns do not create duplicate User Stories, Test Cases, or Bugs.

Run it with **PowerShell 7.3+** (`pwsh`), not Windows PowerShell 5.1 - older
versions have known issues passing values with embedded spaces/commas/quotes
(several bug Titles and Repro Steps here have both) through to a native
command like `az.exe`, and rows can come through mangled.

The script prints one `[create]`/`[link]` line per work item/link as it
goes (46 creates + ~50 links). Takes a minute or two.

### Imported dates

The current Azure DevOps CLI does not expose the REST API's `bypassRules`
option on `az boards work-item create`. Azure DevOps may therefore overwrite
the CSV's `Created Date`/`Changed Date` values with the import time. The import
still works, but R6 (staleness, Flow 4) and defect-ageing alerts (Flow 5) may
not fire for freshly imported items. Everything else in the demo is
unaffected.

## 4. Point at it

Nothing to configure beyond `config.yaml`'s `ado.organization` and `.env`'s
`ADO_PAT` - there are no field names to fill in anymore. Run `python
main.py`, pick the project you just created when prompted, and any of
options 1/3/4/5.

## 5. Import test runs (optional)

`import_test_runs.ps1` loads `ADO_Import_TestRuns.csv` - 3 dummy runs
("Sprint 14 Regression Run 1/2/3", one per test case per run) - into a
**Test Plan you already have** in the project. Unlike `import_ado.ps1`,
this needs a PAT directly (not just `az devops login`), because Test
Plans/Points/Runs aren't covered by the `azure-devops` CLI extension - the
script calls the REST API itself.

```powershell
./import_test_runs.ps1 -Organization "https://dev.azure.com/<your-org>" -Project "<your-project>"
```

It lists the Test Plans already in the project, asks you to pick one, and
asks for an explicit `y/N` confirmation before creating anything. It then:

1. Resolves each test case referenced in the CSV to its real work item (by
   Title, same lookup `import_ado.ps1` uses), and adds any that aren't
   already a Test Point in the plan's root suite (a result only shows up
   under the Test Plan / against a test case's history if it's tied to a
   real Test Point - see the script's `.NOTES` for why).
2. Creates one Test Run per unique `Run Name` in the CSV, patches in the
   `Outcome`/`Comment` for each result, and marks the run Completed.

Reruns are idempotent - test cases already in the suite aren't re-added,
and a `Run Name` that already exists in the plan is skipped. Pass
`-TestPlanId <id>` to skip the picker and fetch that plan directly, or
`-SuiteId <id>` to target a suite other than the plan's root. For example:

```powershell
./import_test_runs.ps1 -Organization "https://dev.azure.com/jax248" `
  -Project "SAPDummyProject" -TestPlanId 7 -SuiteId 8
```

The dummy data tells a small story across the three runs: Run 1 (Aug 10)
fails the same test cases that BUG-1001/1002/1003/1004 were filed against;
Run 2 (Aug 12) shows the IDoc issue fixed but pricing/F110 still failing;
Run 3 (Aug 14) shows everything passing after the transport is applied.

## What the demo data is designed to surface

So you know what to expect rather than wondering if something's broken:

- **Flow 1 (Triage)**: BUG-1002/BUG-1003 share an SAP key (VA02/V1 249/transport
  HZDK900184), and BUG-1005/BUG-1017 are marked `Duplicate Of` explicitly;
  these give the LLM useful evidence for possible duplicate judgment.
  BUG-1011/BUG-1012 are missing fields, so they're candidates for the LLM's
  routing suggestions.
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