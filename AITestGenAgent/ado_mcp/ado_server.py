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

import base64
import os

from fastmcp.client.transports import StdioTransport
from pydantic_ai.mcp import MCPToolset

from config import settings


def get_ado_mcp_toolset() -> MCPToolset:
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

    transport = StdioTransport(command=settings.mcp.command, args=args, env=env)
    return MCPToolset(transport)