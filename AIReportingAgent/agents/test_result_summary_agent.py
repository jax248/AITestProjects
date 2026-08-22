"""
Test-result summarisation narrative agent - NO MCP/tool access. Takes
deterministic roll-up facts (computed in flows/test_result_summary.py from
ADO bug counts + local Tosca execution data) and turns them into a short
status narrative. Does not compute or alter any number itself.
"""
from pydantic_ai import Agent

from agents.gemini_model import build_gemini_model
from agents.prompt_loader import load_prompt
from config import settings
from models.test_result_summary import SummaryNarrative

_agent = Agent(
    build_gemini_model(),
    output_type=SummaryNarrative,
    system_prompt=load_prompt("test_result_summary.md"),
    model_settings={"temperature": settings.gemini.temperature},
)


async def write_narrative(facts_text: str) -> SummaryNarrative:
    result = await _agent.run(facts_text)
    return result.output
