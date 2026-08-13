"""Output models for Flow 3 - Risk-Based Prioritization Assistant."""

from typing import List

from pydantic import BaseModel, Field


class RiskScoredItem(BaseModel):
    id: str
    title: str
    risk_score: int = Field(ge=1, le=5)
    rationale: str


class RiskAssessment(BaseModel):
    items: List[RiskScoredItem] = Field(default_factory=list)