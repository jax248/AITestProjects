"""
Requirement ambiguity/gap analysis agent for Flow 2. Per this project family's
core architectural principle, this Agent has NO MCP toolset - the flow fetches
a user story's title/description/acceptance criteria directly via
ado_actions_agent.get_work_item_details() first, then hands that plain text
to this agent. The agent never decides what to fetch and never sees ADO at
all, which is also stated explicitly in prompts/ambiguity_gap_detection.md.
"""

from pydantic_ai import Agent

from agents.gemini_model import build_gemini_model
from agents.prompt_loader import load_prompt
from config import settings
from models.ambiguity import FindingsResult, UserStoryFindings

_SYSTEM_PROMPT = load_prompt("ambiguity_gap_detection.md")

_agent = Agent(
    build_gemini_model(),
    output_type=FindingsResult,
    system_prompt=_SYSTEM_PROMPT,
    model_settings={"temperature": settings.gemini.temperature},
)


async def analyze_user_story(
    story_id: str, title: str, description: str, acceptance_criteria: str
) -> UserStoryFindings:
    user_prompt = (
        f"User Story ID: {story_id}\n"
        f"Title: {title}\n\n"
        f"Description:\n{description or '(none provided)'}\n\n"
        f"Acceptance Criteria:\n{acceptance_criteria or '(none provided)'}\n"
    )
    result = await _agent.run(user_prompt)
    return UserStoryFindings(
        user_story_id=story_id,
        user_story_title=title,
        findings=result.output.findings,
    )
