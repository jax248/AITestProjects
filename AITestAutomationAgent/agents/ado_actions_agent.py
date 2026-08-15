"""
Direct (non-LLM) ADO lookups - project listing and Test Case work item
listing/fetching. These are all deterministic, known-shape operations with
no judgment involved, so they call the ADO MCP server's tools directly via
ado_mcp/raw_tools.py rather than routing through an LLM agent that has to
decide which tool to call or how to phrase the request.

list_projects() and get_work_item_details() are copied verbatim from the
ADO Test Agent baseline (reusable as-is per the baseline README).
list_test_cases() and get_test_case_details() are new for this project - they
follow the same "confirm real schema via debug_list_tools.py first" pattern
as the rest of this family of agents, and reuse the same wit_query (wiql) /
wit_work_item (get_batch / get) tools already confirmed against a live
server for list_user_stories()/get_work_item_details() in the baseline.

Read-only. This project never writes back to Azure DevOps.
"""

from typing import List

from ado_mcp.raw_tools import call_ado_tool, extract_list
from models.ado_common import ProjectInfo, ProjectList, WorkItemDetails
from models.test_case import TestCaseDetails, TestCaseInfo, TestCaseList


async def list_projects() -> ProjectList:
    payload = await call_ado_tool("core_list_projects", {})
    items = extract_list(payload, keys=("value", "projects"))
    projects = [
        ProjectInfo(id=str(item.get("id")), name=str(item.get("name")))
        for item in items
        if item.get("id") is not None and item.get("name")
    ]
    return ProjectList(projects=projects)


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


async def list_test_cases(project: str) -> TestCaseList:
    """
    Lists all "Test Case" work items in a project via a direct WIQL query,
    then a get_batch call for titles - same two-step pattern as
    list_user_stories() in the ADO Test Agent baseline (wit_query action=wiql
    returns IDs only; wit_work_item action=get_batch fetches field values).
    """
    wiql = (
        "SELECT [System.Id], [System.Title] FROM WorkItems "
        f"WHERE [System.TeamProject] = '{project}' "
        "AND [System.WorkItemType] = 'Test Case' "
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
        return TestCaseList(test_cases=[])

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

    test_cases = []
    for item in items:
        fields = item.get("fields", {}) if isinstance(item, dict) else {}
        item_id = item.get("id") or fields.get("System.Id")
        title = fields.get("System.Title") or item.get("title")
        if item_id is not None and title:
            test_cases.append(TestCaseInfo(id=str(item_id), name=str(title)))

    return TestCaseList(test_cases=test_cases)


async def get_test_case_details(project: str, test_case_id: str) -> TestCaseDetails:
    """
    Fetches one Test Case work item's title/description/steps directly, to
    hand real content to the script generation agent as plain text context.
    Microsoft.VSTS.TCM.Steps is ADO's raw (XML-ish) test steps field - see
    models/test_case.py for why it's passed through unparsed.
    """
    payload = await call_ado_tool(
        "wit_work_item",
        {
            "action": "get",
            "project": project,
            "id": int(test_case_id),
            "fields": [
                "System.Title",
                "System.Description",
                "Microsoft.VSTS.TCM.Steps",
            ],
        },
    )

    if not isinstance(payload, dict):
        raise RuntimeError(f"Expected a work item object but got: {payload!r}")

    item_id = payload.get("id", test_case_id)
    fields = payload.get("fields", {})

    return TestCaseDetails(
        id=str(item_id),
        title=str(fields.get("System.Title", "")),
        description=fields.get("System.Description"),
        steps_raw=fields.get("Microsoft.VSTS.TCM.Steps"),
    )
