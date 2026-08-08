"""
Uses pydantic-ai's current MCPToolset API (toolsets=[...] on Agent, no
run_mcp_servers() context manager needed).

Note: this flow is read-only by design - the system prompt instructs the model
not to create/modify/delete anything in ADO, and there is no confirm-and-push
step anywhere in this flow (matches spec: exploratory results are display-only).
"""

from pydantic_ai import Agent

from agents.gemini_model import build_gemini_model
from agents.prompt_loader import load_prompt
from ado_mcp.ado_server import get_ado_mcp_toolset
from models.exploratory import ExploratoryResult

_SYSTEM_PROMPT = load_prompt("exploratory_tests.md")


def build_exploratory_agent() -> Agent:
    return Agent(
        build_gemini_model(),
        system_prompt=_SYSTEM_PROMPT,
        output_type=ExploratoryResult,
        toolsets=[get_ado_mcp_toolset()],
    )


async def generate_exploratory_ideas(project: str, feature: str | None) -> ExploratoryResult:
    agent = build_exploratory_agent()

    user_prompt_parts = [f"Project: {project}"]
    if feature:
        user_prompt_parts.append(f"Feature: {feature}")
    else:
        user_prompt_parts.append("No specific feature given - cover the project broadly.")

    user_prompt = "\n".join(user_prompt_parts)

    result = await agent.run(user_prompt)
    return result.output