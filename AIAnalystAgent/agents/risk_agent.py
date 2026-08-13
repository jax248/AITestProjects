"""
Risk-scoring agent for Flow 3. Per this project family's core architectural
principle, this Agent has NO MCP toolset - the flow fetches every test
case's own detail, linked user stories, and linked bugs directly via
ado_actions_agent first, then hands the combined plain-text context to this
agent in a single call (ranking needs to see every item at once to score
them relative to each other, not fetch-then-score one at a time).
"""

from pydantic_ai import Agent

from agents.gemini_model import build_gemini_model
from agents.prompt_loader import load_prompt
from config import settings
from models.risk import RiskAssessment

_SYSTEM_PROMPT = load_prompt("risk_prioritization.md")

_agent = Agent(
    build_gemini_model(),
    output_type=RiskAssessment,
    system_prompt=_SYSTEM_PROMPT,
    model_settings={"temperature": settings.gemini.temperature},
)


async def rank_by_risk(context_text: str) -> RiskAssessment:
    result = await _agent.run(context_text)
    return result.output
