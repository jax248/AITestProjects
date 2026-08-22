from typing import List
from pydantic import BaseModel, Field


class ModuleStats(BaseModel):
    """Deterministic - computed in code from Detailed_execution_results.csv."""
    module: str
    total: int
    passed: int
    pass_rate_pct: float


class SeverityCount(BaseModel):
    severity: str
    count: int


class SummaryFacts(BaseModel):
    """All deterministic facts handed to the LLM for narrative-writing only -
    the LLM does not compute any of these numbers itself."""
    rag_status: str
    latest_run_id: str
    latest_pass_rate_pct: float
    pass_rate_trend: List[float]
    module_stats: List[ModuleStats]
    open_defects_by_severity: List[SeverityCount]
    blocker_count: int


class SummaryNarrative(BaseModel):
    """LLM judgment call - turn the deterministic facts into a short,
    human-readable status narrative. No new facts, no new numbers."""
    narrative: str = Field(description="3-5 sentence status narrative for a daily/weekly stakeholder update")
    top_risk: str = Field(description="One sentence naming the single biggest risk right now")
