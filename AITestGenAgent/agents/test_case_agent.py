"""
Uses pydantic-ai's current MCPToolset API (toolsets=[...] on Agent, no
run_mcp_servers() context manager needed - the toolset connects/disconnects
automatically around each run). See ado_mcp/ado_server.py for the toolset
construction.
"""

from pydantic_ai import Agent

from agents.gemini_model import build_gemini_model
from agents.prompt_loader import load_prompt
from ado_mcp.ado_server import get_ado_mcp_toolset
from models.test_case import TestCaseList

_SYSTEM_PROMPT = load_prompt("generate_test_cases.md")


def build_test_case_agent() -> Agent:
    return Agent(
        build_gemini_model(),
        system_prompt=_SYSTEM_PROMPT,
        output_type=TestCaseList,
        toolsets=[get_ado_mcp_toolset()],
    )


async def generate_test_cases(
    project: str,
    user_story_id: str | None,
    reference_test_case_id: str | None,
) -> TestCaseList:
    agent = build_test_case_agent()

    user_prompt_parts = [f"Project: {project}"]

    if user_story_id:
        user_prompt_parts.append(
            f"User Story ID: {user_story_id}\n"
            "Fetch this user story's details and generate test case(s) that verify "
            "its acceptance criteria / described behavior."
        )
    else:
        user_prompt_parts.append(
            "No specific user story provided - use your own judgement about "
            "reasonable test coverage for the project."
        )

    if reference_test_case_id:
        user_prompt_parts.append(f"Reference test case ID: {reference_test_case_id}")
    else:
        user_prompt_parts.append("No reference test case provided - use your own judgement.")

    user_prompt = "\n".join(user_prompt_parts)

    result = await agent.run(user_prompt)
    return result.output