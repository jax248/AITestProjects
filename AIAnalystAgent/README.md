# ADO Analyst Agent

Sibling project to **ADO Test Agent**, reusing the same framework: Python +
Pydantic AI + Gemini + the official Azure DevOps MCP server (`npx -y
@azure-devops/mcp`, PAT auth). See `ado_agent_baseline_context.md` for the
full set of architectural decisions and gotchas this project inherits.

**Character difference from ADO Test Agent:** that project is an *authoring*
tool (generates and pushes new content to ADO). This one is an
*analysis/insight* tool - every flow reads from ADO and produces a report;
**nothing is ever written back.**

## Setup

```bash
pip install -r requirements.txt
cp .env.example .env        # fill in GEMINI_API_KEY and ADO_PAT
```

Edit `config.yaml` and set `ado.organization` to your real Azure DevOps org
name (the part of your ADO URL after `https://dev.azure.com/`).

Run `python debug_list_tools.py` once against your live MCP server before
relying on any flow that hits a tool schema this project *guesses* at (see
the `UNCONFIRMED` notes in `agents/ado_actions_agent.py` - specifically
`get_work_item_full()`'s use of `"expand": "relations"`, and `list_test_cases()`'s
key-shape guessing) - the official docs are known to lag behind what a live
server actually exposes.

## Menu

1. **Recommend UAT Scenarios** - not implemented yet
2. **Requirement Ambiguity & Gap Detection** - flags vague wording, missing/
   incomplete acceptance criteria, internal conflicts, and unresolved
   TBD/TODO markers in selected (or all) user stories. LLM-based (Gemini),
   fed pre-fetched work item text - no tool access of its own.
3. **Risk-Based Prioritization Assistant** - ranks test cases in a chosen
   plan/suite (or the whole project) by relative risk, using linked user
   story priority, linked bug/defect history, and change volatility
   (revision count / recency) as signal. LLM-based, same no-tool-access
   pattern. Optional CSV export.
4. **Traceability & Coverage Analysis** - project-wide scan for user stories
   with no linked test case, orphaned test cases, broken links, and bugs in
   areas with no test coverage. Purely deterministic (no LLM) - see the
   heuristics documented at the top of `flows/traceability_coverage.py`.
   Optional CSV export.
5. **Regression Optimization** - not implemented yet
6. **Exit**

## Project layout

Same shape as ADO Test Agent - `config.py`/`config.yaml`, `ado_mcp/` (server +
raw direct-call tools), `agents/` (Gemini model builder, prompt loader, direct
ADO lookups in `ado_actions_agent.py`, one no-toolset `Agent` per LLM-backed
flow), `flows/` (one orchestration module per menu option + shared
`ui_helpers.py` pickers and `csv_export.py`), `models/` (Pydantic models,
split into `ado_common.py` reused verbatim from the baseline, this project's
own `ado_test_common.py` for test-plan/case/bug/link models, and one output
model module per LLM flow), `prompts/` (one system `.md` file per LLM flow).
