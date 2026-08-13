# ADO Test Agent

A CLI tool that connects to Azure DevOps Test Plans (via the official local ADO MCP
server) and uses Gemini + Pydantic AI for generation, with all Azure DevOps data
fetched via direct (non-LLM) calls to the MCP server, to:

1. **Generate formal test cases** — pick a project, pick one or more user stories
   (multi-select, at least one required), optionally reference an existing test case
   for style, generate, review, optionally modify in a loop, and push to a chosen
   test plan/suite on confirmation.
2. **Generate test data** from a schema — save as CSV, JSON, or skip saving entirely.
3. **Generate exploratory test charters/ideas** — pick a project, pick one or more
   user stories (multi-select, or skip to use every user story in the project),
   display only (never saved to ADO).

This started as a first scaffold and has since been debugged/updated against a real
Azure DevOps org and a real Gemini key. The sections below reflect the **current**
working setup, not the original guesses.

## Prerequisites

- Python 3.10+
- Node.js 20+ (required to run the ADO MCP server via `npx`)
- A Gemini API key (from [aistudio.google.com/apikey](https://aistudio.google.com/apikey))
- An Azure DevOps organization on the **Agile** process template (needed for the
  `User Story` and `Test Case` work item types this tool relies on — the **Basic**
  template does not have these)
- An Azure DevOps **Personal Access Token (PAT)** — see Setup step 5. Required because
  the ADO MCP server's default interactive OAuth login does not support personal
  Microsoft accounts (MSA), which is what most individual/sandbox ADO orgs use.

## Setup

1. Create and activate a virtual environment:
   ```bash
   python -m venv .venv
   source .venv/bin/activate   # on Windows: .venv\Scripts\activate
   ```

2. Install dependencies:
   ```bash
   pip install -r requirements.txt
   ```
   This installs `pydantic-ai-slim` with both the `mcp` and `google` extras — both
   are required (the base `pydantic-ai` package alone is not enough for either the
   ADO MCP connection or the Gemini model).

3. Copy `.env.example` to `.env` and fill in:
   ```
   GEMINI_API_KEY=your-gemini-api-key
   ADO_PAT=your-azure-devops-personal-access-token
   ```
   Neither secret is ever stored in `config.yaml` or committed to source control —
   both are loaded from `.env`, which is gitignored.

4. Edit `config.yaml`:
   - Set `ado.organization` to your Azure DevOps org name (the part after
     `https://dev.azure.com/`).
   - `ado.domains` should include `core`, `test-plans`, and `work-items` - the
     latter is required for any `wit_*` tool (work item fetch/query) and is a
     separate domain from `core`, not included in it.
   - `gemini.model` should be a currently-available Gemini model name (no provider
     prefix needed — see "Gemini model availability" below). Google retires/renames
     models fairly often, so double-check this is still live before assuming a
     failure is a bug.

5. Create the PAT this app needs:
   - In your ADO org, click your profile icon (top right) → **Personal access tokens**
     → **New Token**.
   - Scopes: **Work Items** (Read & Write) and **Test Management** (Read & Write).
   - Copy the token into `ADO_PAT` in `.env` (see step 3). The app base64-encodes it
     itself before handing it to the MCP server — you only need to store the raw token.

6. (Optional but recommended for troubleshooting) Log into Azure CLI:
   ```bash
   az login
   ```
   Not required for this app to run (auth goes through the PAT, not `az login`), but
   useful for manually testing the ADO MCP server standalone if something goes wrong
   (see Troubleshooting below).

## Run

```bash
python main.py
```

You'll see a menu with the three flows described above.

## Project structure

```
ado_test_agent/
├── main.py                   # CLI entrypoint / menu, runs the MCP readiness check at startup
├── config.py                  # loads config.yaml + .env into a validated Settings object
├── config.yaml                 # non-secret settings (model name, ADO org, domains, MCP command, etc.)
├── .env.example                # template for GEMINI_API_KEY and ADO_PAT
├── debug_list_tools.py         # standalone script - dumps the ADO MCP server's real tool
│                                 # names/input schemas, e.g. `python debug_list_tools.py testplan`
├── agents/
│   ├── gemini_model.py          # builds GoogleModel explicitly via GoogleProvider(api_key=...)
│   ├── prompt_loader.py          # loads a prompts/*.md file by filename
│   ├── test_case_agent.py        # Flow 1 - generates + modifies test cases. No MCP tool access -
│   │                               # the user story/reference test case content is fetched directly
│   │                               # (via ado_actions_agent) before this agent ever runs
│   ├── test_data_agent.py        # Flow 2 - generates test data from a schema (no ADO/MCP involved)
│   ├── exploratory_agent.py      # Flow 3 - generates exploratory charters. Also no MCP tool access -
│   │                               # takes an explicit list of already-fetched user story details
│   └── ado_actions_agent.py      # ALL Azure DevOps access in this app goes through here, as direct
│                                   # (non-LLM) calls: list_projects, list_user_stories,
│                                   # get_work_item_details, list_test_plans, list_test_suites,
│                                   # create_and_attach_test_case
├── flows/                     # CLI orchestration per menu option (prompts, pickers, confirm, save/push)
├── models/
│   ├── ado_common.py            # shared ADO entities: ProjectInfo/List, UserStoryInfo/List, WorkItemDetails
│   ├── test_case.py              # TestCase output model + TestPlanInfo/List, TestSuiteInfo/List
│   ├── test_data.py               # schema parsing + dynamic Pydantic model builder
│   └── exploratory.py             # ExploratoryCharter/Result output models
├── prompts/                   # System prompts, one .md file per generation flow, plus
│                                 # modify_test_cases.md for the Flow 1 modification loop
├── ado_mcp/
│   ├── ado_server.py             # builds the MCP connection (PAT auth) + wait_for_ado_mcp_ready()
│   │                               # startup readiness check
│   └── raw_tools.py               # direct (non-LLM) MCP tool calling: resolves real tool names by
│                                    # suffix match, strips the server's "untrusted content" wrapper,
│                                    # and defensively parses response payloads
└── output/                    # Generated test data files (csv/json) land here
```

## What's changed from the original scaffold

If you're comparing against an earlier version of this project, here's what's
different now and why - useful context if you're debugging something that doesn't
match older notes:

- **`mcp/` folder renamed to `ado_mcp/`.** The original name collided with the
  actual `mcp` PyPI package that `pydantic-ai`'s MCP support depends on, causing
  import errors. All references updated accordingly.
- **`pydantic-ai`'s MCP API changed.** `MCPServerStdio` no longer exists in current
  versions - replaced with `MCPToolset` (from `pydantic_ai.mcp`) built on a
  `StdioTransport` (from `fastmcp.client.transports`). This is now only used by
  `ado_mcp.get_ado_mcp_toolset()`, which is currently unused elsewhere in the app -
  see the next point.
- **All Azure DevOps access moved from LLM-driven MCP tool calls to direct calls.**
  Originally, generation agents had MCP tool access and decided for themselves
  which tool to call and how to phrase queries (e.g. constructing WIQL). This
  caused real run-to-run reliability problems - an empty user story list one run
  that returned data the next, or a generated test case that "tested" the ADO
  record instead of the actual feature. Every ADO lookup and write now goes
  through `ado_mcp/raw_tools.py` + `agents/ado_actions_agent.py` as a fixed,
  deterministic call instead. Generation agents (`test_case_agent.py`,
  `exploratory_agent.py`) no longer have any MCP tool access at all - whatever
  ADO content they need is fetched directly first and handed to them as plain
  text context.
- **The ADO MCP server's real tool surface is more consolidated than its own
  docs describe.** Instead of many granular tools, this server exposes a handful
  of action-based tools per domain - e.g. a single `testplan` tool
  (`action: list_plans|list_suites|list_cases`) plus `testplan_test_case_write` /
  `testplan_test_suite_write` / `testplan_test_plan_write` for writes, and
  `wit_query` (`action: wiql`) / `wit_work_item` (`action: get|get_batch`) for
  work items - rather than the separately-named tools the official docs list.
  Confirmed by running `debug_list_tools.py` against a live server rather than
  trusting documentation, which is worth doing again if any of this changes in
  a future server version.
- **Tool results can come wrapped in an "untrusted content" marker.** The MCP
  client adds a prompt-injection-defense wrapper around some tool text output
  (meant for LLM consumers) - `raw_tools.py` strips this before parsing JSON,
  since nothing here reads tool output through an LLM anymore.
- **Test case creation's `steps` field is a specific delimited string, not a
  list.** The real schema expects
  `"1. <action>|<expected>\n2. <action>|<expected>..."` - `_format_steps_for_ado()`
  in `ado_actions_agent.py` builds this from our structured `TestCase` model.
- **Gemini model construction changed.** Originally used a model-string shorthand
  (e.g. `"google-gla:gemini-2.0-flash"`) passed straight to `Agent()`. This proved
  fragile across `pydantic-ai` versions and across which environment variable name
  a given version expects for the API key. Now built explicitly in
  `agents/gemini_model.py` via `GoogleModel(model_name, provider=GoogleProvider(api_key=...))`,
  passing the key straight from `settings.gemini.api_key` - removes both sources
  of version drift in one place.
- **ADO auth switched from interactive OAuth to PAT.** The ADO MCP server's default
  `interactive` auth mode only supports Entra ID work/school accounts - it does not
  work with personal Microsoft accounts (MSA), which most individual/sandbox ADO
  orgs use. `ado_mcp/ado_server.py` now passes `--authentication pat` and supplies
  the token via the `PERSONAL_ACCESS_TOKEN` environment variable (base64-encoded,
  as the MCP server requires), sourced from `ADO_PAT` in `.env`.
- **Project and user story selection are now interactive pickers, not free-text
  input.** Originally you typed the exact ADO project name by hand. Now Flow 1 and
  Flow 3 fetch the real project list via `list_projects()` and show a numbered menu.
  Both flows also fetch `User Story` work items via `list_user_stories()` and let
  you **multi-select** several (comma-separated numbers, e.g. `1,3,5`). In Flow 1,
  at least one user story is required - the flow terminates with a message if none
  are found or none are selected, rather than generating ungrounded content. In
  Flow 3, skipping selection uses every user story in the project instead.
- **Flow 1 has a post-generation modification loop.** After reviewing generated
  test cases, you can describe a change in plain text (e.g. "add a negative test
  case for invalid input on test case 2"), see the updated result, and repeat until
  satisfied - before the push-to-ADO confirmation step.
- **Flow 2's save prompt now supports skipping.** Originally you had to choose CSV
  or JSON. You can now also type `skip` to discard the generated data without saving.
- **Startup now waits for the MCP server to be ready.** `wait_for_ado_mcp_ready()`
  retries a raw connectivity probe (no Gemini call involved) with increasing delay
  before the menu appears, since the first `npx` run can be slow while it resolves
  the package. It's a soft gate - the menu still appears even if it times out,
  since Flow 2 doesn't need ADO/MCP at all.
- **`requirements.txt`** now pins `pydantic-ai-slim[mcp,google]` instead of plain
  `pydantic-ai` - both extras are required for this project to import successfully.

## Gemini model availability

Google retires and renames Gemini models more often than most APIs. If you get a
`404` or a `RESOURCE_EXHAUSTED` with a suspicious `limit: 0`, the model name in
`config.yaml` is very likely stale rather than something being wrong with your key
or code. Check [aistudio.google.com](https://aistudio.google.com) directly for
what's currently available to your account, and update `gemini.model` accordingly.

## Troubleshooting

- **`ModuleNotFoundError: No module named 'pydantic_ai'` / similar import errors** -
  confirm your venv is active (`(.venv)` should show in your prompt) and
  `pip install -r requirements.txt` has actually run in that environment.
- **`ImportError: Please install the mcp package...`** - you have plain
  `pydantic-ai` installed instead of `pydantic-ai-slim[mcp,google]`. Uninstall both
  (`pip uninstall pydantic-ai pydantic-ai-slim mcp -y`) and reinstall from
  `requirements.txt` to avoid a mixed/inconsistent install.
- **"Failed to initialize server session"** - test the ADO MCP server standalone,
  outside this app, to isolate whether the problem is the server itself or our
  Python side:
  ```bash
  npx -y @azure-devops/mcp <your-org> -d core test-plans work-items --authentication pat
  ```
  (You'll need `PERSONAL_ACCESS_TOKEN` set in your shell env, base64-encoded
  `pat:<your-pat>`, for this manual test to authenticate - easier to just let the
  app run it, this is mainly useful to confirm the server itself starts cleanly.)
- **Sign-in error "You can't sign in here with a personal account"** - this means
  the MCP server fell back to interactive OAuth. Confirm `ado_mcp/ado_server.py`
  is passing `--authentication pat` and that `ADO_PAT` is set in `.env`.
- **`No ADO MCP tool found ending in '<name>'`** - the tool name a function in
  `ado_actions_agent.py` expects doesn't match what your server actually exposes.
  Run `python debug_list_tools.py <keyword>` to see the real tool names/schemas
  and adjust the `call_ado_tool(...)` suffix used in the relevant function.
- **`Failed to generate test cases: status_code: 404, ... no longer available`** -
  the model name in `config.yaml` has been retired. See "Gemini model availability"
  above.

## Notes / known gaps

- Error handling throughout is functional but minimal - failures are caught and
  printed, not retried automatically.
- `list_user_stories()` queries specifically for the `User Story` work item type,
  which matches the **Agile** process template. If you point this at a Scrum or
  CMMI project, that type name would need to change to `Product Backlog Item` or
  `Requirement` respectively.
- If you'd rather push different user stories' generated test cases into different
  plans/suites (instead of one shared destination per run), that's not implemented
  yet - currently all test cases generated in one run go to a single
  plan/suite you pick once, at the end.