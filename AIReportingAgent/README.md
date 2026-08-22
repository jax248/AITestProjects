# Argus — SAP Project QE Agent

Built on the reusable **ADO Test Agent** baseline (`ado_agent_baseline_context.md`
/ `ado_agent_reusable_baseline.zip`): Pydantic AI + Gemini for judgment,
the official Azure DevOps MCP server for all ADO access, Rich for the
console UI. Same tech stack, same architecture, same file layout - nothing
reinvented.

## Core architectural principle (carried over unchanged)

**All Azure DevOps access is a direct, deterministic call. No LLM ever
decides which MCP tool to call or how to phrase a query.** Every flow:

1. Fetches ADO data (bugs, test cases) via plain Python functions in
   `agents/ado_actions_agent.py` that call the MCP server directly.
2. Where a rule check is genuinely just "is this field populated / does
   this number cross a threshold", that's plain deterministic Python -
   no LLM involved.
3. Where the task genuinely needs reading and judgment - is this a real
   defect or a flaky test, do these two bugs describe the same root cause,
   how should this data read as a stakeholder narrative - a Gemini
   `Agent` with **no tool access** is given the already-fetched facts as
   plain text and asked to reason over them.

## No hardcoded ADO project

`ado.project` doesn't exist in `config.yaml`. When you pick a menu option
that needs one (1, 3, 4, 5), `main.py` calls
`ado_actions_agent.list_projects()` right then, shows the real list via the
same `choose_from_list()` picker the baseline uses for test plans, and you
choose by number - fresh, every time you pick one of those options. That
choice is threaded as a required `project` parameter through every ADO call
(`list_bugs`, `list_test_cases`, `list_user_stories`,
`get_work_item_details`) and every flow's `run()` - none of them fall back
to a config default. Flow 2 (Report Analysis) is the one exception - it
only reads local Tosca files and never touches ADO, so choosing option 2
skips the picker entirely.

## Menu -> what's deterministic vs LLM judgment

| # | Flow | ADO data (direct call) | Local data (no ADO equivalent) | LLM step? |
|---|------|------------------------|----------------------------------|-----------|
| 1 | AI Defect Triage & Cleanup | `list_bugs()` | - | Yes - near-duplicate detection (semantic, beyond exact SAP-key match) + routing suggestions. Exact-SAP-key clustering is deterministic and done first in code. |
| 2 | Report Analysis & Recommendation | - | JUnit XML, `Detailed_execution_results.csv`, `Run_trend.csv` | Yes - genuine defect vs. flaky vs. locator-drift classification + run narrative. Fact extraction (object/SAP message/transport/history) is deterministic. |
| 3 | Test-Result Summarisation | `list_bugs()` | `Detailed_execution_results.csv`, `Run_trend.csv` | Yes - narrative + top-risk phrasing only. Every number (RAG status, pass rate, defect counts) is computed in code and handed to the LLM as fixed facts it must not alter. |
| 4 | ADO Data Validation (R1-R10) | `list_bugs()`, `list_test_cases()` | `Detailed_execution_results.csv` (R5 only) | **No.** Every R1-R10 check is a fixed rule (field populated? link exists? date stale?) - there's no judgment call to make, so no LLM is used. See `flows/ado_data_validation.py` docstring. |
| 5 | Daily SLA-Breach Monitoring | `list_bugs()` | `Environment_Status_Log.csv`, `Run_trend.csv`, `ADO_SLA_Definitions.xlsx` | **No**, same reasoning as #4 - threshold breach is a fixed comparison. |

This split isn't arbitrary - it's a direct application of the baseline's
rule: give the LLM tool access or a judgment task only where a fixed rule
genuinely can't do the job. Flows 4 and 5 originally looked like natural
LLM candidates ("analyse the data quality", "monitor SLAs") but on
inspection are pure rule evaluation, so they stayed deterministic.

## Setup

```bash
pip install -r requirements.txt
cp .env.example .env        # fill in GEMINI_API_KEY and ADO_PAT
```

Edit `config.yaml`:
- `ado.organization` - your ADO org name (the part after `dev.azure.com/`)
- `ado.sap_transaction_field` / `sap_message_field` / `sap_transport_field` /
  `automation_status_field` / `tosca_tcid_field` - see "Custom field names"
  below, **these are placeholders and will not work unedited**

There's no `ado.project` setting to fill in - Argus asks you to pick a
project right after you choose a menu option that needs one. Nothing about
which project gets used is ever hardcoded.

```bash
python main.py
```

## Custom field names — verify before running (important)

SAP Transaction, SAP Message, Transport ID, Automation Status, and the
Tosca-tcid mapping are **not standard ADO fields**. They only exist if your
project's Bug/Test Case work item types were customised with them. The
reference names in `config.yaml` are placeholders and need to be confirmed
against your real project, the same way the baseline context doc insists on
verifying MCP tool schemas rather than trusting docs:

1. Run `python debug_list_tools.py wit_work_item` to confirm the tool name/
   shape is what's expected.
2. Fetch one known bug directly (e.g. via a small ad-hoc script calling
   `agents.ado_actions_agent.get_work_item_details` or a raw `wit_work_item`
   `get` call with `"fields": []` to get everything back) and inspect the
   full `fields` dict for the real custom field reference names.
3. Update the five `*_field` entries in `config.yaml` to match.

If a field name is wrong, that field just comes back `None` for every
bug/test case - it won't crash, but R10 (SAP key completeness), R5/R8, and
the triage flow's SAP-key clustering will silently find nothing. If Flow 1
or Flow 4 report suspiciously few/zero results, check this first.

## Known extension points (unconfirmed against a live server)

Carried over honestly from the baseline context doc rather than papered
over:

- **Work item links** (Linked Test Case / Linked Requirement / Duplicate
  Of) - `agents/ado_actions_agent.py`'s `_extract_linked_id()` looks for a
  `relations` key on `wit_work_item` `get_batch` results. The baseline's
  confirmed schema only verified the `fields` parameter, not whether
  `get_batch` returns relations at all. If it doesn't on your server,
  R2/R3/R7/R9 (Flow 4) and the "missing link" signal will show 0 exceptions
  even where real ones exist. Verify with `debug_list_tools.py` /  a raw
  `get` call before trusting these four rules' results.
- **R5's ADO<->Tosca join** - needs `ado.tosca_tcid_field` populated on
  every in-scope Test Case work item with its Tosca `tcid` (e.g.
  `TC-SD-0032`). Without it, R5 simply finds nothing to flag rather than
  guessing at a mapping.
- Everything under "Confirmed ADO MCP server tool schemas" in
  `ado_agent_baseline_context.md` applies here unchanged - re-verify
  against your installed server version before relying on exact behaviour.

## Loading the sample bugs/test cases into a real ADO project

Bugs and test cases are now fetched **live from ADO**, not read from CSV.
If you want to test Argus against the original sample dataset
(`ADO_Bugs_Seed.csv`, `ADO_TestCases_and_Requirements.csv` from the earlier
prototype), those need to actually exist as work items in your ADO project
first, with the custom SAP/automation/Tosca-tcid fields populated. Use an
`import_ado.ps1`-style script (Azure CLI `az boards`) to load them - see the
earlier CSV-based prototype's `input/import_ado.ps1` for a starting stub;
it will need the same field-name updates as above.

## Project layout

```
argus/
├── main.py                        # CLI entrypoint, MCP readiness check, Rich menu loop
├── config.py / config.yaml         # settings - copied from baseline, extended with
│                                     # the 5 custom field names (no ado.project - see below)
├── .env.example                     # GEMINI_API_KEY + ADO_PAT template
├── debug_list_tools.py               # verify live MCP tool schemas before trusting any of the above
├── ado_mcp/
│   ├── ado_server.py                  # copied verbatim from baseline
│   └── raw_tools.py                   # copied verbatim from baseline
├── agents/
│   ├── gemini_model.py                 # copied verbatim
│   ├── prompt_loader.py                # copied verbatim
│   ├── ado_actions_agent.py            # direct ADO calls: list_projects/list_bugs/
│   │                                     # list_test_cases/list_user_stories/get_work_item_details
│   ├── defect_triage_agent.py          # LLM, no toolset - Flow 1's judgment step
│   ├── report_analysis_agent.py        # LLM, no toolset - Flow 2's judgment step
│   └── test_result_summary_agent.py    # LLM, no toolset - Flow 3's judgment step
├── flows/
│   ├── defect_triage.py                # Flow 1
│   ├── report_analysis.py              # Flow 2
│   ├── test_result_summary.py          # Flow 3
│   ├── ado_data_validation.py          # Flow 4 - deterministic only, no LLM
│   └── sla_breach_monitoring.py        # Flow 5 - deterministic only, no LLM
├── models/
│   ├── ado_common.py                   # ProjectInfo/UserStoryInfo/WorkItemDetails (baseline) +
│   │                                     # BugInfo/TestCaseInfo (new, incl. SAP + Tosca-tcid fields)
│   ├── defect_triage.py                # Flow 1 output models
│   ├── report_analysis.py              # Flow 2 output models
│   └── test_result_summary.py          # Flow 3 output models
├── prompts/
│   ├── defect_triage.md
│   ├── report_analysis.md
│   └── test_result_summary.md
├── external_data/
│   ├── loader.py                       # loads local Tosca/SLA data - the only data with no ADO equivalent
│   └── input/                           # JUnit_XML.xml, Detailed_execution_results.csv,
│                                          # Run_trend.csv, Environment_Status_Log.csv,
│                                          # ADO_SLA_Definitions.xlsx (sample data, already included)
├── ui/
│   └── console_ui.py                   # copied verbatim
└── output/                             # saved Markdown reports land here
```

## Why some data stays local instead of moving to ADO

Bugs, test cases, and requirements are ADO work items, so they're fetched
live via MCP. Tosca test execution results (JUnit XML, per-test detail, run
trend), the environment readiness log, and the SLA/data-quality rulebook are
**not** ADO work items - there's nothing to fetch them from in ADO, so
`external_data/loader.py` reads them from disk, exactly as the original
CSV-based prototype did. Swap the files in `external_data/input/` for your
real Tosca exports and SLA workbook when you have them; the sample files
already there are what's been validated against.