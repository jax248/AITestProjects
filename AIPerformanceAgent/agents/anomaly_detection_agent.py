"""
Agent 2 - Anomaly Detection. No toolset: baseline results, peak-run
results, and SLA targets are fetched via input_files.py and handed in as
plain text.
"""

from pydantic_ai import Agent

from agents.gemini_model import build_gemini_model
from agents.prompt_loader import load_prompt
from models.anomaly_detection import AnomalyDetectionResult


def build_anomaly_detection_agent() -> Agent:
    return Agent(
        build_gemini_model(),
        output_type=AnomalyDetectionResult,
        system_prompt=load_prompt("anomaly_detection.md"),
    )


async def detect_anomalies(
    nfr_sla_text: str, baseline_results_text: str, peak_results_text: str
) -> AnomalyDetectionResult:
    agent = build_anomaly_detection_agent()
    prompt = (
        f"NFR/SLA document (SLA targets):\n{nfr_sla_text}\n\n"
        f"NeoLoad baseline results (learn 'normal' from this):\n{baseline_results_text}\n\n"
        f"NeoLoad peak run under test (evaluate this against the baseline and SLA):\n"
        f"{peak_results_text}"
    )
    result = await agent.run(prompt)
    return result.output
