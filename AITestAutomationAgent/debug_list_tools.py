"""
Standalone debug script - dumps every tool the ADO MCP server currently
exposes, with its description and full input schema. Not part of the main
app; run this directly whenever we need to see the real tool surface instead
of guessing from documentation that may be out of date for your installed
server version.

Usage:
    python debug_list_tools.py                  # dump everything
    python debug_list_tools.py testplan          # only tools whose name contains "testplan"
"""

import asyncio
import json
import sys

from fastmcp import Client

from ado_mcp.ado_server import _build_transport


async def main() -> None:
    filter_text = sys.argv[1].lower() if len(sys.argv) > 1 else None

    async with Client(_build_transport()) as client:
        tools = await client.list_tools()

    print(f"\n{len(tools)} tool(s) exposed by the server:\n")

    for tool in tools:
        if filter_text and filter_text not in tool.name.lower():
            continue
        print(f"=== {tool.name} ===")
        if getattr(tool, "description", None):
            print(f"Description: {tool.description}")
        schema = getattr(tool, "inputSchema", None) or getattr(tool, "input_schema", None)
        if schema:
            print("Input schema:")
            print(json.dumps(schema, indent=2))
        else:
            print("Input schema: (none found - check tool object's other attributes)")
        print()


if __name__ == "__main__":
    asyncio.run(main())
