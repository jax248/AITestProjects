"""
Shared test-plan/test-case/bug/link entity models used across the analyst
flows that need more than the base Project/UserStory/WorkItemDetails models
in models/ado_common.py (which is copied verbatim from the ado_test_agent
baseline and left untouched). Sibling file rather than an edit to
ado_common.py, so that file stays a clean drop-in copy for future sibling
projects too.
"""

from typing import List, Optional

from pydantic import BaseModel, Field


class TestPlanInfo(BaseModel):
    id: str
    name: str


class TestPlanList(BaseModel):
    plans: List[TestPlanInfo]


class TestSuiteInfo(BaseModel):
    id: str
    name: str


class TestSuiteList(BaseModel):
    suites: List[TestSuiteInfo]


class TestCaseInfo(BaseModel):
    id: str
    name: str  # test case title - named `name` so it works with the shared
    # choose_from_list()/choose_multiple_from_list() pickers in flows/ui_helpers.py


class TestCaseList(BaseModel):
    cases: List[TestCaseInfo]


class BugInfo(BaseModel):
    id: str
    title: str


class BugList(BaseModel):
    bugs: List[BugInfo]


class WorkItemLink(BaseModel):
    """One relation edge parsed out of a work item's `relations` array."""

    rel: str  # ADO relation type string, e.g. "System.LinkTypes.Related"
    target_id: Optional[str] = None  # work item id parsed out of the relation url, if resolvable
    url: Optional[str] = None


class WorkItemFull(BaseModel):
    """
    A fuller work item snapshot than models.ado_common.WorkItemDetails - adds
    type/state/priority/area/changed-date/revision-count (risk-scoring
    signals) and parsed relation links (traceability signal). Used by the
    risk prioritization and traceability/coverage flows; the ambiguity flow
    only needs the lighter WorkItemDetails from ado_common.py.
    """

    id: str
    title: str
    work_item_type: Optional[str] = None
    state: Optional[str] = None
    priority: Optional[str] = None
    area_path: Optional[str] = None
    changed_date: Optional[str] = None
    revision: Optional[int] = None
    links: List[WorkItemLink] = Field(default_factory=list)
