"""
Agent 3 - Root Cause Analysis. No toolset: flagged anomalies (from Agent 2's
saved output), infra/APM monitor data, and the architecture diagram are all
fetched/loaded directly and handed in - the diagram as native multimodal
image/PDF content rather than OCR'd text, so the model can reason over
topology visually.

NOTE: BinaryContent is the pydantic-ai construct for multimodal parts as of
the version pinned in requirements.txt - verify against the installed
version before relying on this (same "confirm live, don't trust docs"
discipline as the ADO MCP tool schemas in the baseline).
"""

from typing import Optional, Tuple

from pydantic_ai import Agent, BinaryContent

from agents.gemini_model import build_gemini_model
from agents.prompt_loader import load_prompt
from models.root_cause import RootCauseResult


def build_root_cause_agent() -> Agent:
    return Agent(
        build_gemini_model(),
        output_type=RootCauseResult,
        system_prompt=load_prompt("root_cause.md"),
    )


async def analyze_root_cause(
    anomalies_json: str,
    infra_monitors_text: str,
    diagram: Optional[Tuple[bytes, str]],
) -> RootCauseResult:
    agent = build_root_cause_agent()
    text_part = (
        f"Flagged anomalies from Agent 2 (Anomaly Detection):\n{anomalies_json}\n\n"
        f"Infrastructure/APM monitor data (same timeline as the anomalies above):\n"
        f"{infra_monitors_text}"
    )

    if diagram:
        data, media_type = diagram
        prompt = [text_part, BinaryContent(data=data, media_type=media_type)]
    else:
        prompt = text_part  # degrade gracefully if the diagram is missing

    result = await agent.run(prompt)
    return result.output
