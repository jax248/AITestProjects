"""
Report analysis judgment agent - NO MCP/tool access. Takes pre-extracted
failure facts (from JUnit XML + Detailed_execution_results.csv, parsed
deterministically in flows/report_analysis.py) as plain text and returns a
classification + recommendation per failure, plus a run narrative.
"""
from pydantic_ai import Agent

from agents.gemini_model import build_gemini_model
from agents.prompt_loader import load_prompt
from config import settings
from models.report_analysis import ReportAnalysisResult

_agent = Agent(
    build_gemini_model(),
    output_type=ReportAnalysisResult,
    system_prompt=load_prompt("report_analysis.md"),
    model_settings={"temperature": settings.gemini.temperature},
)


async def analyse_failures(failures_text: str) -> ReportAnalysisResult:
    result = await _agent.run(failures_text)
    return result.output
