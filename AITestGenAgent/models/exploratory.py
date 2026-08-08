from typing import List, Optional

from pydantic import BaseModel, Field


class ExploratoryCharter(BaseModel):
    title: str = Field(..., description="Short title for this exploratory charter/idea")
    area: Optional[str] = Field(None, description="Feature or area this charter targets")
    mission: str = Field(
        ..., description="The exploratory mission statement - what to explore and why"
    )
    ideas: List[str] = Field(..., description="Specific things to try / test ideas")


class ExploratoryResult(BaseModel):
    charters: List[ExploratoryCharter]
