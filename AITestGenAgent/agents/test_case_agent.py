"""
No MCP toolset here anymore - this agent is now a pure text-generation task.
Whatever ADO content it needs (the user story, the reference test case) is
fetched directly via agents/ado_actions_agent.py's get_work_item_details()
BEFORE the agent runs, and handed to it as plain text context. The LLM never
calls an MCP tool itself - all ADO access in this project goes through direct
(non-LLM) calls now.
"""

from typing import List

from pydantic_ai import Agent

from agents.ado_actions_agent import get_work_item_details
from agents.gemini_model import build_gemini_model
from agents.prompt_loader import load_prompt
from models.test_case import TestCase, TestCaseList

_SYSTEM_PROMPT = load_prompt("generate_test_cases.md")
_MODIFY_SYSTEM_PROMPT = load_prompt("modify_test_cases.md")


def build_test_case_agent() -> Agent:
    return Agent(
        build_gemini_model(),
        system_prompt=_SYSTEM_PROMPT,
        output_type=TestCaseList,
    )


async def generate_test_cases(
    project: str,
    user_story_id: str | None,
    reference_test_case_id: str | None,
) -> TestCaseList:
    agent = build_test_case_agent()

    user_prompt_parts = [f"Project: {project}"]

    if user_story_id:
        story = await get_work_item_details(project, user_story_id)
        user_prompt_parts.append(
            "User Story (this is the primary requirement source - generate test "
            "case(s) that verify THIS content, not the record itself):\n"
            f"Title: {story.title}\n"
            f"Description: {story.description or '(none provided)'}\n"
            f"Acceptance Criteria: {story.acceptance_criteria or '(none provided)'}"
        )
    else:
        user_prompt_parts.append(
            "No specific user story provided - use your own judgement about "
            "reasonable test coverage for the project."
        )

    if reference_test_case_id:
        reference = await get_work_item_details(project, reference_test_case_id)
        user_prompt_parts.append(
            "Reference test case (use for style/structure/coverage reference "
            "only - do not simply duplicate it):\n"
            f"Title: {reference.title}\n"
            f"Description: {reference.description or '(none provided)'}"
        )
    else:
        user_prompt_parts.append("No reference test case provided - use your own judgement.")

    user_prompt = "\n\n".join(user_prompt_parts)

    result = await agent.run(user_prompt)
    return result.output


async def modify_test_cases(test_cases: List[TestCase], instructions: str) -> TestCaseList:
    """
    Applies a free-text modification request to an existing set of test cases and
    returns the full updated set. No ADO access needed here - this is a pure
    text-editing task over already-generated content, not a fresh generation.
    """
    agent = Agent(
        build_gemini_model(),
        system_prompt=_MODIFY_SYSTEM_PROMPT,
        output_type=TestCaseList,
    )

    current = TestCaseList(test_cases=test_cases)
    user_prompt = (
        f"Current test cases (JSON): {current.model_dump_json()}\n\n"
        f"Modification request: {instructions}"
    )

    result = await agent.run(user_prompt)
    return result.output