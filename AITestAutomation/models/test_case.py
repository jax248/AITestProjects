"""Models for Azure DevOps "Test Case" work items, used by the Automation
Script Generation flow (menu option 2)."""

from typing import List, Optional

from pydantic import BaseModel


class TestCaseInfo(BaseModel):
    id: str
    name: str  # holds the test case's title - named `name` so it works with
    # the shared choose_from_list()/choose_multiple_from_list() picker
    # helpers used across flows


class TestCaseList(BaseModel):
    test_cases: List[TestCaseInfo]


class TestCaseDetails(BaseModel):
    """Full content for one test case, fetched directly (no LLM involved) and
    handed to the script generation agent as plain text context."""

    id: str
    title: str
    description: Optional[str] = None
    # Raw value of the Microsoft.VSTS.TCM.Steps field. Azure DevOps stores
    # this as an XML-ish string (<steps><step><parameterizedString>...
    # </parameterizedString></step></steps>). We deliberately do NOT parse
    # it here - it's passed to the LLM as-is and the generation prompt tells
    # the model how to read it. Parsing ADO's step XML properly is out of
    # scope for this "simple, assume standard locators" generator.
    steps_raw: Optional[str] = None
