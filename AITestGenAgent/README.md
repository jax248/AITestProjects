# ADO Test Agent

A CLI tool that connects to Azure DevOps Test Plans (via the official local ADO MCP
server) and uses Gemini + Pydantic AI to:

1. **Generate formal test cases** — pick a project, pick one or more user stories
   (multi-select), optionally reference an existing test case for style, generate,
   review, and push to a chosen test plan/suite on confirmation.
2. **Generate test data** from a schema — save as CSV, JSON, or skip saving entirely.
3. **Generate exploratory test charters/ideas** — pick a project, optionally name a
   feature, display only (never saved to ADO).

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
├── main.py                   # CLI entrypoint / menu
├── config.py                  # loads config.yaml + .env into a validated Settings object
├── config.yaml                 # non-secret settings (model name, ADO org, MCP command, etc.)
├── .env.example                # template for GEMINI_API_KEY and ADO_PAT
├── agents/
│   ├── gemini_model.py          # builds GoogleModel explicitly via GoogleProvider(api_key=...)
│   ├── prompt_loader.py          # loads a prompts/*.md file by filename
│   ├── test_case_agent.py        # Flow 1 - generates test cases (project + user story + optional reference)
│   ├── test_data_agent.py        # Flow 2 - generates test data from a schema (no ADO/MCP involved)
│   ├── exploratory_agent.py      # Flow 3 - generates exploratory charters (read-only ADO access)
│   └── ado_actions_agent.py      # Shared ADO lookups: list_projects, list_user_stories,
│                                   # list_test_plans, list_test_suites, create_and_attach_test_case
├── flows/                     # CLI orchestration per menu option (prompts, pickers, confirm, save/push)
├── models/
│   ├── ado_common.py            # shared ADO entities: ProjectInfo/List, UserStoryInfo/List
│   ├── test_case.py              # TestCase output model + TestPlanInfo/List, TestSuiteInfo/List
│   ├── test_data.py               # schema parsing + dynamic Pydantic model builder
│   └── exploratory.py             # ExploratoryCharter/Result output models
├── prompts/                   # System prompts, one .md file per generation flow
├── ado_mcp/
│   └── ado_server.py            # builds the ADO MCP toolset connection (PAT auth)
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
  `StdioTransport` (from `fastmcp.client.transports`). The `Agent` constructor
  argument changed from `mcp_servers=[...]` to `toolsets=[...]`, and the
  `async with agent.run_mcp_servers():` context manager is no longer needed -
  toolsets connect/disconnect automatically around each `agent.run()` call.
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
  Flow 1 additionally fetches `User Story` work items for the chosen project via
  `list_user_stories()` and lets you **multi-select** several (comma-separated
  numbers, e.g. `1,3,5`) to generate test cases against each one in a single run.
- **Flow 2's save prompt now supports skipping.** Originally you had to choose CSV
  or JSON. You can now also type `skip` to discard the generated data without saving.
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
  npx -y @azure-devops/mcp <your-org> -d core test-plans --authentication pat
  ```
  (You'll need `PERSONAL_ACCESS_TOKEN` set in your shell env, base64-encoded
  `pat:<your-pat>`, for this manual test to authenticate - easier to just let the
  app run it, this is mainly useful to confirm the server itself starts cleanly.)
- **Sign-in error "You can't sign in here with a personal account"** - this means
  the MCP server fell back to interactive OAuth. Confirm `ado_mcp/ado_server.py`
  is passing `--authentication pat` and that `ADO_PAT` is set in `.env`.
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