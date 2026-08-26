"""
Defect triage judgment agent - NO MCP toolset. Takes the already-fetched bug
list as plain text and returns possible duplicate clusters + routing suggestions.
Fetching bugs is a direct ado_actions_agent.list_bugs() call; this agent only
does the part that needs reading/reasoning.
"""
from pydantic_ai import Agent

from agents.gemini_model import build_gemini_model
from agents.prompt_loader import load_prompt
from config import settings
from models.defect_triage import TriageResult

_agent = Agent(
    build_gemini_model(),
    output_type=TriageResult,
    system_prompt=load_prompt("defect_triage.md"),
    model_settings={"temperature": settings.gemini.temperature},
)


async def analyse_bugs(bugs_text: str) -> TriageResult:
    result = await _agent.run(bugs_text)
    return result.output
