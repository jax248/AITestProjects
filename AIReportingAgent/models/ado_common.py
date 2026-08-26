"""Shared ADO entity models used across more than one flow (e.g. project selection,
used by both the test case flow and the exploratory flow)."""

from typing import List, Optional

from pydantic import BaseModel


class ProjectInfo(BaseModel):
    id: str
    name: str


class ProjectList(BaseModel):
    projects: List[ProjectInfo]


class TestRunInfo(BaseModel):
    """One Azure DevOps Test Plans run and its summary metadata."""
    id: str
    name: str
    status: Optional[str] = None
    result: Optional[str] = None
    finish_time: Optional[str] = None
    definition_name: Optional[str] = None
    total_tests: Optional[int] = None
    passed_tests: Optional[int] = None
    failed_tests: Optional[int] = None
    incomplete_tests: Optional[int] = None
    not_applicable_tests: Optional[int] = None
    error_tests: Optional[int] = None
    start_time: Optional[str] = None


class TestRunList(BaseModel):
    test_runs: List[TestRunInfo]


class UserStoryInfo(BaseModel):
    id: str
    name: str  # holds the user story's title - named `name` so it works with the
    # shared _choose_from_list() picker helper used across flows


class UserStoryList(BaseModel):
    stories: List[UserStoryInfo]


class WorkItemDetails(BaseModel):
    id: str
    title: str
    description: Optional[str] = None
    acceptance_criteria: Optional[str] = None


class BugInfo(BaseModel):
    """One ADO Bug work item, with the standard fields plus the project's
    SAP-specific fields (parsed from System.Tags - see TAG_PREFIXES in
    agents/ado_actions_agent.py, not real ADO custom fields)."""
    id: str
    title: str
    state: str
    severity: Optional[str] = None
    assigned_to: Optional[str] = None
    area_path: Optional[str] = None
    tags: Optional[str] = None
    created_date: Optional[str] = None
    changed_date: Optional[str] = None
    resolved_reason: Optional[str] = None
    repro_steps: Optional[str] = None
    sap_transaction: Optional[str] = None
    sap_message: Optional[str] = None
    sap_transport: Optional[str] = None
    linked_test_case_id: Optional[str] = None
    linked_requirement_id: Optional[str] = None
    duplicate_of_id: Optional[str] = None


class BugList(BaseModel):
    bugs: List[BugInfo]


class TestCaseInfo(BaseModel):
    """One ADO Test Case work item."""
    id: str
    title: str
    state: Optional[str] = None
    area_path: Optional[str] = None
    tags: Optional[str] = None
    automation_status: Optional[str] = None
    linked_requirement_id: Optional[str] = None
    tosca_tcid: Optional[str] = None
    steps: Optional[str] = None


class TestCaseList(BaseModel):
    test_cases: List[TestCaseInfo]