from typing import List, Optional
from pydantic import BaseModel, Field


class FailureFacts(BaseModel):
    """Deterministic per-failure facts extracted in code from JUnit XML +
    Detailed_execution_results.csv history - no judgment involved."""
    tcid: str
    name: str
    suite: Optional[str] = None
    run_id: Optional[str] = None
    message: Optional[str] = None
    failed_object: Optional[str] = None
    sap_message: Optional[str] = None
    transport: Optional[str] = None
    linked_defect: Optional[str] = None
    history_statuses: List[str] = Field(default_factory=list)


class FailureClassification(BaseModel):
    """LLM judgment call per failure - is this a genuine product defect, a
    flaky test, or automation locator drift, and what's the recommendation."""
    tcid: str
    classification: str = Field(
        description="One of: genuine defect, flaky test, automation locator drift"
    )
    probable_cause: str = Field(description="One or two sentences on the likely root cause")
    recommendation: str = Field(
        description="One sentence: raise defect / temporarily skip and monitor / fix automation / other"
    )


class ReportAnalysisResult(BaseModel):
    classifications: List[FailureClassification]
    run_narrative: str = Field(description="Short paragraph summarising this run's health and biggest risk")
