from typing import List, Optional
from pydantic import BaseModel, Field


class NearDuplicateCluster(BaseModel):
    """LLM judgment call about bugs that may describe the same issue."""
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
