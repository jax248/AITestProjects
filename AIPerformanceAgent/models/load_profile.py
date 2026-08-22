from typing import List, Optional

from pydantic import BaseModel


class PopulationRecommendation(BaseModel):
    transaction_name: str
    neoload_population: str  # e.g. "Sales Order Create"
    target_arrival_rate: str  # e.g. "45000/hr peak, 28000/hr normal"
    think_time_seconds: str  # e.g. "8-15s uniform"
    concurrent_users: int


class ProfileMismatch(BaseModel):
    """A place where a proposed/existing test profile doesn't match the
    production volume assumptions in the NFR/SLA doc."""

    area: str
    issue: str
    recommendation: str


class LoadProfileResult(BaseModel):
    summary: str
    populations: List[PopulationRecommendation]
    mismatches: List[ProfileMismatch] = []
    notes: Optional[str] = None
