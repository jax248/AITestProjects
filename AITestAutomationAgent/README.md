# AITestAutomation

A small CLI, built on the same framework/architecture as the ADO Test Agent
baseline (Pydantic AI + Gemini + the official Azure DevOps MCP server via
direct/deterministic calls only - no LLM ever decides which ADO tool to call).

## Menu

```
1. Self Healing Locators - Tosca              (Not Implemented Yet)
2. Automation Script Generation - Tosca        <-- working
3. Visual (Image Based) Validations            (Not Implemented Yet)
4. NLP Test Case to Script Assistance - CoPilot (Not Implemented Yet)
5. Flaky Test Detection and Quarantine         (Not Implemented Yet)
6. Exit
```

Only **option 2** is functional in this version. The rest show
"Not Implemented Yet" - they're listed to show the intended scope of the
tool.

All console output goes through a single shared Rich `Console` instance in
`ui/console_ui.py` - there are no bare `print()`/`input()` calls anywhere in
the app (menus, pickers, spinners, and status messages are all styled
consistently). The one exception is `debug_list_tools.py`, which is a
standalone script outside the main app (per the baseline's reusable-files
list) and keeps its plain `print()` output.

## What option 2 does

1. Connects to Azure DevOps (via the local ADO MCP server) and lists your
   projects - pick one.
2. Lists all **Test Case** work items in that project - pick one or more
   (comma-separated, e.g. `1,3,5`).
3. Fetches each selected test case's title, description, and steps directly
   (no LLM involved in the fetch - see the architecture note below).
4. Makes one Gemini call to generate a single Playwright + TypeScript file
   (`.spec.ts`) with one `test()` per selected test case. The model assumes
   **standard, reasonable locators and flow** for whatever each test case
   describes - it has no real application to inspect, so selectors are
   sensible placeholders, not guaranteed to match a real app.
5. Prints the generated script in the CLI, then asks if you'd like to save
   it as a `.ts` file under `output/`.

This is read-only against Azure DevOps (it never creates/updates work items)
and the generated script is never executed - it's for review/reference only.

## Setup

1. `python -m venv .venv && source .venv/bin/activate` (or your preferred
   env manager)
2. `pip install -r requirements.txt`
3. `cp .env.example .env` and fill in:
   - `GEMINI_API_KEY` - from https://aistudio.google.com/app/apikey (free tier)
   - `ADO_PAT` - an Azure DevOps Personal Access Token (Work Items: Read
     scope is enough; this project never writes to ADO). PAT auth is used
     instead of interactive OAuth because interactive mode only supports
     Entra ID work/school accounts, not personal Microsoft accounts.
4. Edit `config.yaml` - set `ado.organization` to your real Azure DevOps org
   name (the part of your ADO URL after `https://dev.azure.com/`).
5. Node.js must be installed (the ADO MCP server runs via `npx
   @azure-devops/mcp`; the first run downloads it, which can take a moment).
6. `python main.py`

## Architecture notes (inherited from the ADO Test Agent baseline)

- **All Azure DevOps access is a direct, deterministic call** - see
  `agents/ado_actions_agent.py` and `ado_mcp/raw_tools.py`. No `Agent` in
  this project has ADO MCP tool access (`toolsets=[...]`); an LLM never
  decides which ADO tool to call or how to phrase a query.
- The one LLM step (`agents/script_generation_agent.py`) has **no tool
  access at all** - it's handed already-fetched test case text as a plain
  string and only does generation/reasoning over that text.
- `debug_list_tools.py` dumps the live ADO MCP server's actual tool
  names/schemas - useful if a future flow needs a new direct ADO lookup and
  you want to confirm the real tool surface rather than trust docs.
- If the ADO MCP server isn't ready yet on startup (e.g. first-time `npx`
  download), the CLI retries with backoff and shows progress before showing
  the menu, then proceeds either way - the not-implemented options don't
  need ADO/MCP at all.
- **Rich console UI**: every flow is built against `ui/console_ui.py`
  (a single shared `Console()` instance) rather than plain-text
  `print()`/`input()`. `ado_mcp/ado_server.py`'s readiness check imports
  `ui.console_ui` locally inside the function that needs it, not at module
  top, to avoid a circular import - the same gotcha called out in the
  baseline context.

## Project layout

```
AITestAutomation/
├── main.py                        # CLI entrypoint, MCP readiness check, 6-option menu loop
├── config.py / config.yaml         # settings (non-secret) + .env (secrets)
├── .env.example
├── requirements.txt
├── debug_list_tools.py             # standalone - dump live ADO MCP tool names/schemas
├── agents/
│   ├── gemini_model.py              # explicit GoogleModel+GoogleProvider construction
│   ├── prompt_loader.py             # load_prompt(filename)
│   ├── ado_actions_agent.py         # direct ADO calls: list_projects, list_test_cases,
│   │                                 # get_work_item_details, get_test_case_details
│   └── script_generation_agent.py   # option 2's LLM step - NO toolset
├── flows/
│   ├── generate_script.py           # option 2's orchestration, built against ui.console_ui
│   └── not_implemented.py           # stub for options 1, 3, 4, 5
├── models/
│   ├── ado_common.py                # ProjectInfo/List, UserStoryInfo/List, WorkItemDetails
│   ├── test_case.py                 # TestCaseInfo/List, TestCaseDetails
│   └── script_generation.py         # GeneratedScript output model
├── prompts/
│   └── script_generation.md          # system prompt for the script generation agent
├── ui/
│   └── console_ui.py                 # single shared Console() + all display/prompt helpers
├── ado_mcp/
│   ├── ado_server.py                 # MCP transport/session/readiness helpers
│   └── raw_tools.py                  # direct-call machinery (call_ado_tool, etc.)
└── output/                            # generated .ts files land here
```