"""
Agent 1 - Load Profile Modelling. No toolset: content is fetched via
input_files.py and handed in as plain text. The agent's only job is
judgment over already-fetched content, same as every generation agent in
the ADO Test Agent baseline.
"""

from pydantic_ai import Agent

from agents.gemini_model import build_gemini_model
from agents.prompt_loader import load_prompt
from models.load_profile import LoadProfileResult


def build_load_profile_agent() -> Agent:
    return Agent(
        build_gemini_model(),
        output_type=LoadProfileResult,
        system_prompt=load_prompt("load_profile.md"),
    )


async def generate_load_profile(nfr_sla_text: str, baseline_results_text: str) -> LoadProfileResult:
    agent = build_load_profile_agent()
    prompt = (
        f"NFR/SLA document (volume assumptions):\n{nfr_sla_text}\n\n"
        f"NeoLoad baseline transaction results:\n{baseline_results_text}"
    )
    result = await agent.run(prompt)
    return result.output
