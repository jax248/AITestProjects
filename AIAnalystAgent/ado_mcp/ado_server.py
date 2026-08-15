"""
Builds the connection to the local Azure DevOps MCP server
(https://github.com/microsoft/azure-devops-mcp), run via `npx @azure-devops/mcp`.

Uses PAT (Personal Access Token) auth rather than the default interactive OAuth
mode. Interactive mode only supports Entra ID work/school accounts - it does
not work with personal Microsoft accounts (MSA), which is what a lot of
individual/sandbox ADO orgs are signed up with. PAT auth sidesteps that
entirely. See: https://github.com/microsoft/azure-devops-mcp/blob/main/docs/GETTINGSTARTED.md

The ADO MCP server expects the PAT as a base64-encoded "<anything>:<pat>"
string in the PERSONAL_ACCESS_TOKEN environment variable of the subprocess.
We do that encoding here from the raw PAT in settings.ado.pat, so the .env
file only needs to hold the plain token.

Uses pydantic-ai's current MCPToolset + fastmcp StdioTransport API (as of the
pydantic-ai docs checked while building this). If pydantic-ai's API changes
again after this was written, check https://ai.pydantic.dev/mcp/client/ for
the current import paths.
"""

import asyncio
import base64
import os

from fastmcp import Client
from fastmcp.client.transports import StdioTransport
from pydantic_ai.mcp import MCPToolset

from config import settings


def _build_transport() -> StdioTransport:
    args = [
        *settings.mcp.args,
        settings.ado.organization,
        "-d",
        *settings.ado.domains,
        "--authentication",
        "pat",
    ]

    encoded_pat = base64.b64encode(f"pat:{settings.ado.pat}".encode("utf-8")).decode("utf-8")
    # Merge with the current process env (not replace it) so PATH/etc still resolve
    # for the npx subprocess - only add/override PERSONAL_ACCESS_TOKEN.
    env = {**os.environ, "PERSONAL_ACCESS_TOKEN": encoded_pat}

    return StdioTransport(command=settings.mcp.command, args=args, env=env)


def get_ado_mcp_toolset() -> MCPToolset:
    """
    Currently unused - every flow in this project now fetches ADO data via
    direct calls (ado_mcp/raw_tools.py + agents/ado_actions_agent.py) rather
    than giving an LLM agent tool access. Left in place in case a future flow
    genuinely needs an LLM to decide which tool to call (open-ended
    exploration where the right query isn't known ahead of time) - for
    anything with a known, fixed data need, prefer a direct call instead.
    """
    return MCPToolset(_build_transport())


async def check_ado_mcp_session() -> None:
    """
    Raw connectivity probe - opens an MCP client session directly (no Gemini
    call involved) and lists the server's tools, then closes. Raises on
    failure. Used by wait_for_ado_mcp_ready() so retries don't burn a Gemini
    API call just to check whether the ADO MCP server subprocess is ready.

    VERIFY: `from fastmcp import Client` import path against your installed
    fastmcp version if this starts failing after an update.
    """
    async with Client(_build_transport()) as client:
        await client.list_tools()


async def wait_for_ado_mcp_ready(
    max_attempts: int = 6, initial_delay: float = 3.0, backoff: float = 1.5
) -> bool:
    """
    Retries the raw MCP session probe with increasing delay between attempts,
    showing progress via a spinner as it goes. Returns True once the server
    responds, False if it never does within max_attempts.

    The most common cause of a slow/failed first connection is npx resolving
    and downloading the @azure-devops/mcp package for the first time - once
    npx has it cached locally, subsequent startups are typically much faster.

    Local import: importing ui.console_ui at module level here risks a
    circular import depending on how things are wired (this module is
    imported very early, from main.py, before other modules that also touch
    ui.console_ui have finished initializing) - see the Console UI gotcha in
    the baseline context doc.
    """
    from ui.console_ui import print_error, print_success, spinner

    delay = initial_delay
    for attempt in range(1, max_attempts + 1):
        try:
            with spinner(f"Connecting to Azure DevOps MCP server (attempt {attempt}/{max_attempts})..."):
                await check_ado_mcp_session()
            print_success("Connected to Azure DevOps MCP server.")
            return True
        except Exception as exc:  # noqa: BLE001
            print_error(f"Not ready yet: {exc}")
            if attempt < max_attempts:
                with spinner(f"Retrying in {delay:.0f}s..."):
                    await asyncio.sleep(delay)
                delay *= backoff

    return False