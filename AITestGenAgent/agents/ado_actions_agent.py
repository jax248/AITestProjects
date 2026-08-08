"""
Dedicated tool-calling agents for the concrete ADO actions needed once the user
confirms they want to push a generated test case: list plans, list suites, then
create the test case and add it to the chosen plan/suite.

These are deliberately narrow (no free-form generation) - each one's job is to
call the relevant ADO MCP tool(s) and return structured data, never to write
anything unless explicitly instructed to in create_and_attach_test_case.

Uses pydantic-ai's current MCPToolset API (toolsets=[...] on Agent).
"""

from pydantic_ai import Agent

from agents.gemini_model import build_gemini_model
from ado_mcp.ado_server import get_ado_mcp_toolset
from models.ado_common import ProjectList, UserStoryList
from models.test_case import TestCase, TestPlanList, TestSuiteList

_LIST_PROJECTS_PROMPT = (
    "You are a tool-calling assistant with access to Azure DevOps MCP tools. "
    "Call the appropriate tool to list all projects in the organization and "
    "return them in the structured format defined by the response schema. "
    "Do not generate, invent, or modify anything - only report what the tool returns."
)

_LIST_USER_STORIES_PROMPT = (
    "You are a tool-calling assistant with access to Azure DevOps MCP tools. "
    "Given a project name, query for work items of type 'User Story' in that "
    "project (prefer active/non-closed items if the tool supports filtering by "
    "state, but include all if it does not) and return them in the structured "
    "format defined by the response schema, using each work item's ID and Title. "
    "Do not generate, invent, or modify anything - only report what the tool returns."
)

_LIST_PLANS_PROMPT = (
    "You are a tool-calling assistant with access to Azure DevOps MCP tools. "
    "Given a project name, call the appropriate tool to list its test plans and "
    "return them in the structured format defined by the response schema. "
    "Do not generate, invent, or modify anything - only report what the tool returns."
)

_LIST_SUITES_PROMPT = (
    "You are a tool-calling assistant with access to Azure DevOps MCP tools. "
    "Given a project name and a test plan ID, call the appropriate tool to list "
    "the test suites in that plan and return them in the structured format "
    "defined by the response schema. Do not generate, invent, or modify anything - "
    "only report what the tool returns."
)

_CREATE_AND_ATTACH_PROMPT = (
    "You are a tool-calling assistant with access to Azure DevOps MCP tools. "
    "You will be given a fully-specified test case (title, objective, "
    "preconditions, steps, priority) along with a project, test plan ID, and "
    "test suite ID. Create the test case as a work item using the appropriate "
    "tool, then add it to the given test suite using the appropriate tool. "
    "Do not modify the content of the test case - use it exactly as given."
)


async def list_projects() -> ProjectList:
    agent = Agent(
        build_gemini_model(),
        system_prompt=_LIST_PROJECTS_PROMPT,
        output_type=ProjectList,
        toolsets=[get_ado_mcp_toolset()],
    )
    result = await agent.run("List all projects in the organization.")
    return result.output


async def list_user_stories(project: str) -> UserStoryList:
    agent = Agent(
        build_gemini_model(),
        system_prompt=_LIST_USER_STORIES_PROMPT,
        output_type=UserStoryList,
        toolsets=[get_ado_mcp_toolset()],
    )
    result = await agent.run(f"Project: {project}")
    return result.output


async def list_test_plans(project: str) -> TestPlanList:
    agent = Agent(
        build_gemini_model(),
        system_prompt=_LIST_PLANS_PROMPT,
        output_type=TestPlanList,
        toolsets=[get_ado_mcp_toolset()],
    )
    result = await agent.run(f"Project: {project}")
    return result.output


async def list_test_suites(project: str, plan_id: str) -> TestSuiteList:
    agent = Agent(
        build_gemini_model(),
        system_prompt=_LIST_SUITES_PROMPT,
        output_type=TestSuiteList,
        toolsets=[get_ado_mcp_toolset()],
    )
    result = await agent.run(f"Project: {project}\nTest plan ID: {plan_id}")
    return result.output


async def create_and_attach_test_case(
    project: str, plan_id: str, suite_id: str, test_case: TestCase
) -> str:
    """Returns the agent's final text/status output describing what was created."""
    agent = Agent(
        build_gemini_model(),
        system_prompt=_CREATE_AND_ATTACH_PROMPT,
        toolsets=[get_ado_mcp_toolset()],
    )
    user_prompt = (
        f"Project: {project}\n"
        f"Test plan ID: {plan_id}\n"
        f"Test suite ID: {suite_id}\n"
        f"Test case (JSON): {test_case.model_dump_json()}"
    )
    result = await agent.run(user_prompt)
    return str(result.output)