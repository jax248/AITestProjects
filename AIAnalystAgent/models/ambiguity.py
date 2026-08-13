"""Output models for Flow 2 - Requirement Ambiguity & Gap Detection."""

from enum import Enum
from typing import List

from pydantic import BaseModel, Field


class FindingCategory(str, Enum):
    AMBIGUITY = "ambiguity"
    MISSING_CRITERIA = "missing_criteria"
    CONFLICT = "conflict"
    OPEN_QUESTION = "open_question"


class Finding(BaseModel):
    category: FindingCategory
    description: str
    quoted_source_text: str


class FindingsResult(BaseModel):
    """
    Raw model output for a single user story. Deliberately does NOT include
    user_story_id/title - those are already known from ADO before the call is
    made, so the flow attaches them afterward (models/ambiguity.py's
    UserStoryFindings) rather than asking the model to echo back data it was
    already given, which just invites transcription drift.
    """

    findings: List[Finding] = Field(default_factory=list)


class UserStoryFindings(BaseModel):
    user_story_id: str
    user_story_title: str
    findings: List[Finding] = Field(default_factory=list)


class AmbiguityReport(BaseModel):
    results: List[UserStoryFindings] = Field(default_factory=list)
