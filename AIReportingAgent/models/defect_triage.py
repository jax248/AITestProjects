from typing import List, Optional
from pydantic import BaseModel, Field


class ExactKeyCluster(BaseModel):
    """Deterministic cluster - bugs sharing the same non-empty SAP
    Transaction+Message+Transport. Computed in code, not by the LLM."""
    member_ids: List[str]
    sap_transaction: Optional[str] = None
    sap_message: Optional[str] = None
    sap_transport: Optional[str] = None


class NearDuplicateCluster(BaseModel):
    """LLM judgment call - bugs whose titles/repro steps describe the same
    underlying issue even though their SAP keys don't match exactly (or are
    missing). This is the part that needs real reading/reasoning, not a
    string-similarity heuristic."""
    member_ids: List[str] = Field(description="ADO bug IDs in this cluster, at least 2")
    reason: str = Field(description="One sentence: why these look like the same underlying issue")
    confidence: str = Field(description="One of: high, medium, low")


class RoutingSuggestion(BaseModel):
    bug_id: str
    suggested_severity: Optional[str] = None
    suggested_component: Optional[str] = None
    suggested_owner: Optional[str] = None
    rationale: str = Field(description="One sentence explaining the suggestion")


class TriageResult(BaseModel):
    near_duplicates: List[NearDuplicateCluster]
    routing_suggestions: List[RoutingSuggestion] = Field(
        description="Only for bugs missing Severity, Area Path/component, or Assigned To"
    )
