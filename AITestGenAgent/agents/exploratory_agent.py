"""
No MCP toolset here - relevant user stories' full details are fetched
directly via agents/ado_actions_agent.py (get_work_item_details) BEFORE the
agent runs, and handed to it as plain text context. The LLM never calls an
MCP tool itself.

Which user stories to use is decided by the caller (flows/exploratory_tests.py)
- either an explicit list the user picked, or every user story in the project
if they chose not to pick specific ones. An optional feature focus can also be
passed alongside the stories as extra context.

Note: this flow is read-only by design - there is no confirm-and-push step
anywhere in this flow (matches spec: exploratory results are display-only).
"""

from typing import List

from pydantic_ai import Agent

from agents.ado_actions_agent import get_work_item_details
from agents.gemini_model import build_gemini_model
from agents.prompt_loader import load_prompt
from models.exploratory import ExploratoryResult

_SYSTEM_PROMPT = load_prompt("exploratory_tests.md")


def build_exploratory_agent() -> Agent:
    return Agent(
        build_gemini_model(),
        system_prompt=_SYSTEM_PROMPT,
        output_type=ExploratoryResult,
    )


async def generate_exploratory_ideas(
    project: str, user_story_ids: List[str], feature: str | None = None
) -> ExploratoryResult:
    """
    user_story_ids: the IDs to base charters on. The caller passes either the
    user's specific selection, or every user story ID in the project if the
    user skipped selection - either way, this function just fetches full
    details for whatever IDs it's given.

    feature: an optional free-text focus area the user wants emphasized -
    passed alongside the fetched user stories as additional context, not used
    to filter which stories get included.
    """
    agent = build_exploratory_agent()

    detail_blocks = []
    for story_id in user_story_ids:
        details = await get_work_item_details(project, story_id)
        detail_blocks.append(
            f"- {details.title} (id: {details.id})\n"
            f"  Description: {details.description or '(none provided)'}\n"
            f"  Acceptance Criteria: {details.acceptance_criteria or '(none provided)'}"
        )

    stories_context = "\n".join(detail_blocks) if detail_blocks else "(no user stories provided)"

    user_prompt_parts = [
        f"Project: {project}",
        f"User stories to base exploratory charters on:\n{stories_context}",
    ]

    if feature:
        user_prompt_parts.append(
            f"Specific feature/area to focus exploration on: {feature}\n"
            "Weight your charters toward this focus area where it's relevant to "
            "the user stories above, without ignoring other clearly important "
            "coverage those stories imply."
        )
    else:
        user_prompt_parts.append("No specific feature focus given - cover the user stories broadly.")

    user_prompt = "\n\n".join(user_prompt_parts)

    result = await agent.run(user_prompt)
    return result.output