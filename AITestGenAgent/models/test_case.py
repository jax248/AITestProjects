from typing import List, Optional

from pydantic import BaseModel, Field


class TestStep(BaseModel):
    action: str = Field(..., description="The action to perform in this step")
    expected_result: str = Field(..., description="The expected outcome of this step")


class TestCase(BaseModel):
    title: str = Field(..., description="Short descriptive title of the test case")
    objective: str = Field(..., description="What this test case is verifying")
    preconditions: Optional[str] = Field(
        None, description="Any setup required before running the test"
    )
    steps: List[TestStep] = Field(..., description="Ordered list of test steps")
    priority: Optional[str] = Field(None, description="Priority, e.g. 1 (highest) - 4 (lowest)")


class TestCaseList(BaseModel):
    """Wrapper output type - the agent may generate more than one test case per run."""

    test_cases: List[TestCase]


class TestPlanInfo(BaseModel):
    id: str
    name: str


class TestSuiteInfo(BaseModel):
    id: str
    name: str


class TestPlanList(BaseModel):
    plans: List[TestPlanInfo]


class TestSuiteList(BaseModel):
    suites: List[TestSuiteInfo]
