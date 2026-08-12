"""
Direct (non-LLM) ADO lookups and actions - project/user story/test plan/test
suite listing, and creating+attaching a test case. These are all deterministic
operations with no judgment involved, so they call the ADO MCP server's tools
directly via ado_mcp/raw_tools.py rather than routing through an LLM agent that
has to decide which tool to call or how to phrase the request.

Module name/location kept as agents/ado_actions_agent.py (despite no longer
using an Agent) so flows/*.py don't need any import changes.

Test-plan-related tool names, actions, and required parameters below were
confirmed against a live server's tools/list output (not guessed from
documentation) - see debug_list_tools.py. The live server exposes a
CONSOLIDATED tool surface, different from the official docs:
  - "testplan" (read-only, action=list_plans|list_suites|list_cases)
  - "testplan_test_plan_write" (action=create)
  - "testplan_test_suite_write" (action=create|add_test_cases)
  - "testplan_test_case_write" (action=create|update_steps)
Notably, testplan_test_case_write's "steps" parameter is NOT a list of
objects - it's a single string formatted as
"1. Step one|Expected result one\n2. Step two|Expected result two".

What's still unverified: the exact JSON *response* shape of each call (the
schemas we confirmed are input schemas only). Extraction below tries several
plausible key names and raises with the raw payload attached if none match -
so a mismatch here shows up as a clear, fixable error rather than silent
wrong data.

list_user_stories() uses "wit_query" (action=wiql) and "wit_work_item"
(action=get_batch) - also confirmed against a live tools/list dump, same as
the testplan tools above. Note these differ from the official docs' separate
"wit_query_by_wiql"/"wit_get_work_items_batch_by_ids" tool names - this
server consolidates the work-items domain the same way it consolidates
test-plans.
"""

from typing import List, Optional

from ado_mcp.raw_tools import call_ado_tool, extract_list
from models.ado_common import (
    ProjectInfo,
    ProjectList,
    UserStoryInfo,
    UserStoryList,
    WorkItemDetails,
)
from models.test_case import TestCase, TestPlanInfo, TestPlanList, TestSuiteInfo, TestSuiteList


async def list_projects() -> ProjectList:
    payload = await call_ado_tool("core_list_projects", {})
    items = extract_list(payload, keys=("value", "projects"))
    projects = [
        ProjectInfo(id=str(item.get("id")), name=str(item.get("name")))
        for item in items
        if item.get("id") is not None and item.get("name")
    ]
    return ProjectList(projects=projects)


async def list_user_stories(project: str) -> UserStoryList:
    wiql = (
        "SELECT [System.Id], [System.Title] FROM WorkItems "
        f"WHERE [System.TeamProject] = '{project}' "
        "AND [System.WorkItemType] = 'User Story' "
        "ORDER BY [System.Id]"
    )
    query_payload = await call_ado_tool(
        "wit_query", {"action": "wiql", "project": project, "wiql": wiql, "top": 500}
    )
    refs = extract_list(query_payload, keys=("workItems", "value"))
    ids: List[int] = []
    for ref in refs:
        if "id" in ref:
            ids.append(int(ref["id"]))

    if not ids:
        return UserStoryList(stories=[])

    batch_payload = await call_ado_tool(
        "wit_work_item",
        {
            "action": "get_batch",
            "project": project,
            "ids": ids,
            "fields": ["System.Id", "System.Title"],
        },
    )
    items = extract_list(batch_payload, keys=("value", "workItems"))

    stories = []
    for item in items:
        fields = item.get("fields", {}) if isinstance(item, dict) else {}
        item_id = item.get("id") or fields.get("System.Id")
        title = fields.get("System.Title") or item.get("title")
        if item_id is not None and title:
            stories.append(UserStoryInfo(id=str(item_id), name=str(title)))

    return UserStoryList(stories=stories)


async def get_work_item_details(project: str, work_item_id: str) -> WorkItemDetails:
    """
    Fetches a single work item's title/description/acceptance criteria directly
    - used to hand real content to a generation agent as plain context, instead
    of giving that agent MCP tool access and letting it decide to fetch things
    itself. Works for any work item type that has these fields (user stories,
    and test cases both do, since test cases are work items too).
    """
    payload = await call_ado_tool(
        "wit_work_item",
        {
            "action": "get",
            "project": project,
            "id": int(work_item_id),
            "fields": [
                "System.Title",
                "System.Description",
                "Microsoft.VSTS.Common.AcceptanceCriteria",
            ],
        },
    )

    if not isinstance(payload, dict):
        raise RuntimeError(f"Expected a work item object but got: {payload!r}")

    item_id = payload.get("id", work_item_id)
    fields = payload.get("fields", {})

    return WorkItemDetails(
        id=str(item_id),
        title=str(fields.get("System.Title", "")),
        description=fields.get("System.Description"),
        acceptance_criteria=fields.get("Microsoft.VSTS.Common.AcceptanceCriteria"),
    )


async def _call_testplan_read(action: str, project: str, **extra) -> List[dict]:
    """
    Calls the consolidated "testplan" read tool for one action, following
    continuationToken pagination until exhausted. Returns the combined raw
    item list (not yet parsed into our models) - key name to extract from
    each page is left to the caller since it differs by action.
    """
    all_items: List[dict] = []
    continuation_token: Optional[str] = None

    while True:
        args = {"action": action, "project": project, **extra}
        if continuation_token:
            args["continuationToken"] = continuation_token

        payload = await call_ado_tool("testplan", args)

        # Try the plausible key names for this action's result list
        items = extract_list(
            payload,
            keys=("testPlans", "testSuites", "testCases", "plans", "suites", "cases", "value"),
        )
        all_items.extend(items)

        continuation_token = payload.get("continuationToken") if isinstance(payload, dict) else None
        if not continuation_token:
            break

    return all_items


async def list_test_plans(project: str) -> TestPlanList:
    raw_plans = await _call_testplan_read("list_plans", project)
    plans = [
        TestPlanInfo(id=str(item.get("id")), name=str(item.get("name")))
        for item in raw_plans
        if item.get("id") is not None and item.get("name")
    ]
    return TestPlanList(plans=plans)


def _flatten_suites(items: List[dict]) -> List[dict]:
    """
    list_suites can return a nested hierarchical structure. Flatten it so the
    picker can show every suite regardless of nesting depth. Adjust the
    child-key name here if a live response uses something other than
    "children"/"subSuites"/"suites".
    """
    flat = []
    for item in items:
        flat.append(item)
        for child_key in ("children", "subSuites", "suites"):
            children = item.get(child_key)
            if isinstance(children, list) and children:
                flat.extend(_flatten_suites(children))
                break
    return flat


async def list_test_suites(project: str, plan_id: str) -> TestSuiteList:
    raw_suites = await _call_testplan_read("list_suites", project, planId=int(plan_id))
    raw_suites = _flatten_suites(raw_suites)
    suites = [
        TestSuiteInfo(id=str(item.get("id")), name=str(item.get("name")))
        for item in raw_suites
        if item.get("id") is not None and item.get("name")
    ]
    return TestSuiteList(suites=suites)


def _format_steps_for_ado(steps) -> str:
    """
    testplan_test_case_write expects steps as a single string:
    "1. <action>|<expected>\n2. <action>|<expected>..."
    Strip any literal "|" or newline out of the individual field text first,
    since those characters are the format's own delimiters.
    """
    lines = []
    for i, step in enumerate(steps, start=1):
        action = step.action.replace("|", "-").replace("\n", " ").strip()
        expected = step.expected_result.replace("|", "-").replace("\n", " ").strip()
        lines.append(f"{i}. {action}|{expected}")
    return "\n".join(lines)


async def create_and_attach_test_case(
    project: str, plan_id: str, suite_id: str, test_case: TestCase
) -> str:
    create_args = {
        "action": "create",
        "project": project,
        "title": test_case.title,
        "steps": _format_steps_for_ado(test_case.steps),
    }
    if test_case.priority and test_case.priority.strip().isdigit():
        create_args["priority"] = int(test_case.priority.strip())

    create_payload = await call_ado_tool("testplan_test_case_write", create_args)

    new_id = None
    if isinstance(create_payload, dict):
        new_id = create_payload.get("id")
    if new_id is None:
        raise RuntimeError(
            f"Could not find the new test case's ID in the create response: {create_payload!r}"
        )

    await call_ado_tool(
        "testplan_test_suite_write",
        {
            "action": "add_test_cases",
            "project": project,
            "planId": int(plan_id),
            "suiteId": int(suite_id),
            "testCaseIds": [str(new_id)],
        },
    )

    return f"Created test case '{test_case.title}' (id: {new_id}) and added it to the suite."