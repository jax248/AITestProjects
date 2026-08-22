from typing import List, Optional

from pydantic import BaseModel


class ProbableCause(BaseModel):
    anomaly_reference: str  # which anomaly this explains, e.g. "Pricing SLA breach at 21:24"
    probable_cause: str  # e.g. "HANA CPU >90% + expensive-statement spike -> likely DB contention"
    supporting_evidence: List[str] = []
    tier: str  # e.g. "database", "application", "network", "unknown"
    confidence: str  # "low" | "medium" | "high" - the agent's own stated confidence


class RootCauseResult(BaseModel):
    summary: str
    probable_causes: List[ProbableCause]
    confirmation_note: str = (
        "Correlation is not proof - each probable cause above needs human "
        "confirmation before being treated as a conclusion."
    )
    diagram_reference_notes: Optional[str] = None
