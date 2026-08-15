"""
Direct (non-LLM) ADO lookups - project/user story/test plan/test suite/test
case/bug listing, plus fuller work-item snapshots (type/state/priority/area/
changed-date/revision/links) used for risk scoring and traceability analysis.
These are all deterministic operations with no judgment involved, so they
call the ADO MCP server's tools directly via ado_mcp/raw_tools.py rather than
routing through an LLM agent that has to decide which tool to call or how to
phrase the request.

Unlike the ado_test_agent baseline this file was copied from, EVERY function
here is read-only - this project (ado_analyst_agent) never writes back to
ADO, so there is no create_and_attach_test_case()-style function and no
models.test_case.TestCase import. New/changed models specific to this
project live in models/ado_test_common.py instead of models/test_case.py.

list_projects(), list_user_stories(), and get_work_item_details() below are
reused verbatim from the baseline (agents/ado_actions_agent.py) - same
confirmed tool names/schemas, same defensive extraction. Everything from
list_test_plans() onward is new for this project.
"""

import re
from typing import Dict, List, Optional, Tuple

from ado_mcp.raw_tools import call_ado_tool, extract_list
from ui.console_ui import print_warning
from models.ado_common import (
    ProjectInfo,
    ProjectList,
    UserStoryInfo,
    UserStoryList,
    WorkItemDetails,
)
from models.ado_test_common import (
    BugInfo,
    BugList,
    TestCaseInfo,
    TestCaseList,
    TestPlanInfo,
    TestPlanList,
    TestSuiteInfo,
    TestSuiteList,
    WorkItemFull,
    WorkItemLink,
)


# ---------------------------------------------------------------------------
# Reused verbatim from the ado_test_agent baseline
# ---------------------------------------------------------------------------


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
    Fetches a single work item's title/description/acceptance criteria
    directly - used to hand real content to an analysis agent as plain
    context, instead of giving that agent MCP tool access and letting it
    decide to fetch things itself. Works for any work item type that has
    these fields (user stories, and test cases both do, since test cases are
    work items too).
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


# ---------------------------------------------------------------------------
# New for this project - test plans/suites/cases (read-only)
# ---------------------------------------------------------------------------


async def _call_testplan_read(action: str, project: str, **extra) -> List[dict]:
    """
    Calls the consolidated "testplan" read tool for one action, following
    continuationToken pagination until exhausted. Returns the combined raw
    item list (not yet parsed into our models) - key name to extract from
    each page is left to the caller since it differs by action. Copied
    unchanged from the baseline's private helper of the same name.
    """
    all_items: List[dict] = []
    continuation_token: Optional[str] = None

    while True:
        args = {"action": action, "project": project, **extra}
        if continuation_token:
            args["continuationToken"] = continuation_token

        payload = await call_ado_tool("testplan", args)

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
    "children"/"subSuites"/"suites". Copied unchanged from the baseline.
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


async def list_test_cases(project: str, plan_id: str, suite_id: str) -> TestCaseList:
    """
    CONFIRMED (via Azure DevOps REST docs) that the nested object here comes
    in two different shapes depending on API version, and NEITHER reliably
    carries a title:
      - legacy "test" API: {"testCase": {"id": "39", "url": "...", "webUrl": "..."}}
        - no name/title field at all.
      - newer Test Plan API: {"workItem": {...WorkItemDetails...}} - titles
        may live inside a "workItemFields" array rather than a flat "name",
        which isn't worth betting parsing logic on either.

    So this only pulls the id out of whichever shape shows up (or a bare
    top-level "id"), then resolves every title with one reliable batch
    work-item fetch - the same pattern list_user_stories()/list_bugs() use.
    This was the actual cause of "No test cases found to rank" despite cases
    existing: the old code required a name field straight out of list_cases
    and silently dropped every row that didn't have one, which was all of
    them.
    """
    raw_cases = await _call_testplan_read(
        "list_cases", project, planId=int(plan_id), suiteId=int(suite_id)
    )

    ids: List[int] = []
    seen_ids = set()
    for item in raw_cases:
        if not isinstance(item, dict):
            continue
        nested = item.get("workItem") or item.get("testCase") or {}
        cid = nested.get("id") if isinstance(nested, dict) else None
        if cid is None:
            cid = item.get("id")
        if cid is None:
            continue
        cid_int = int(cid)
        if cid_int not in seen_ids:
            seen_ids.add(cid_int)
            ids.append(cid_int)

    if raw_cases and not ids:
        sample_keys = sorted(raw_cases[0].keys()) if isinstance(raw_cases[0], dict) else []
        print_warning(
            f"[list_test_cases] Got {len(raw_cases)} raw item(s) from ADO but couldn't find "
            f"an id under 'workItem', 'testCase', or the top level on any of them. "
            f"Sample item keys: {sample_keys}. The response shape differs from what's expected - "
            "inspect it with debug_list_tools.py and adjust list_test_cases()."
        )

    if not ids:
        return TestCaseList(cases=[])

    batch_payload = await call_ado_tool(
        "wit_work_item",
        {
            "action": "get_batch",
            "project": project,
            "ids": ids,
            "fields": ["System.Id", "System.Title"],
        },
    )
    batch_items = extract_list(batch_payload, keys=("value", "workItems"))

    titles: Dict[int, str] = {}
    for wi in batch_items:
        fields = wi.get("fields", {}) if isinstance(wi, dict) else {}
        wid = wi.get("id") or fields.get("System.Id")
        title = fields.get("System.Title") or wi.get("title")
        if wid is not None and title:
            titles[int(wid)] = str(title)

    cases = [
        TestCaseInfo(id=str(cid), name=titles.get(cid, f"(untitled test case #{cid})"))
        for cid in ids
    ]
    return TestCaseList(cases=cases)


async def list_all_test_cases(project: str) -> TestCaseList:
    """
    Project-wide scan across every test plan/suite - used when a flow lets
    the user skip the plan/suite picker (e.g. Flow 3 with no plan chosen, or
    Flow 4 which is project-wide by nature). De-dupes by id since a test case
    can appear in more than one suite.
    """
    plans = await list_test_plans(project)
    all_cases: List[TestCaseInfo] = []
    seen_ids = set()
    for plan in plans.plans:
        suites = await list_test_suites(project, plan.id)
        for suite in suites.suites:
            cases = await list_test_cases(project, plan.id, suite.id)
            for c in cases.cases:
                if c.id not in seen_ids:
                    seen_ids.add(c.id)
                    all_cases.append(c)
    return TestCaseList(cases=all_cases)


# ---------------------------------------------------------------------------
# New for this project - bugs (read-only)
# ---------------------------------------------------------------------------


async def list_bugs(project: str) -> BugList:
    wiql = (
        "SELECT [System.Id], [System.Title] FROM WorkItems "
        f"WHERE [System.TeamProject] = '{project}' "
        "AND [System.WorkItemType] = 'Bug' "
        "ORDER BY [System.Id]"
    )
    query_payload = await call_ado_tool(
        "wit_query", {"action": "wiql", "project": project, "wiql": wiql, "top": 1000}
    )
    refs = extract_list(query_payload, keys=("workItems", "value"))
    ids = [int(r["id"]) for r in refs if "id" in r]
    if not ids:
        return BugList(bugs=[])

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
    bugs = []
    for item in items:
        fields = item.get("fields", {}) if isinstance(item, dict) else {}
        item_id = item.get("id") or fields.get("System.Id")
        title = fields.get("System.Title") or item.get("title")
        if item_id is not None and title:
            bugs.append(BugInfo(id=str(item_id), title=str(title)))
    return BugList(bugs=bugs)


# ---------------------------------------------------------------------------
# New for this project - fuller work item snapshot + link resolution
# ---------------------------------------------------------------------------

_WORK_ITEM_URL_ID_RE = re.compile(r"/workItems/(\d+)\s*$", re.IGNORECASE)


def _parse_link_target_id(url: Optional[str]) -> Optional[str]:
    if not url:
        return None
    match = _WORK_ITEM_URL_ID_RE.search(url)
    return match.group(1) if match else None


async def get_work_item_full(project: str, work_item_id: str) -> WorkItemFull:
    """
    Fetches a fuller work item snapshot than get_work_item_details() - adds
    type/state/priority/area/changed-date/revision-count (risk-scoring
    signals) and parsed relation links (traceability signal).

    CONFIRMED against a live server: the "expand" argument must be one of the
    capitalized enum values "None" | "Relations" | "Fields" | "Links" | "All"
    - a lowercase "relations" is rejected outright with a Zod validation
    error. Using "Relations" here to pull back the relation links needed for
    risk-scoring context and traceability analysis.
    """
    payload = await call_ado_tool(
        "wit_work_item",
        {
            "action": "get",
            "project": project,
            "id": int(work_item_id),
            "fields": [
                "System.Title",
                "System.WorkItemType",
                "System.State",
                "Microsoft.VSTS.Common.Priority",
                "System.AreaPath",
                "System.ChangedDate",
                "System.Rev",
            ],
            "expand": "Relations",
        },
    )
    if not isinstance(payload, dict):
        raise RuntimeError(f"Expected a work item object but got: {payload!r}")

    item_id = payload.get("id", work_item_id)
    fields = payload.get("fields", {})
    raw_relations = payload.get("relations") or []

    links: List[WorkItemLink] = []
    for rel in raw_relations:
        if not isinstance(rel, dict):
            continue
        url = rel.get("url")
        links.append(
            WorkItemLink(
                rel=str(rel.get("rel", "")),
                target_id=_parse_link_target_id(url),
                url=url,
            )
        )

    priority = fields.get("Microsoft.VSTS.Common.Priority")

    return WorkItemFull(
        id=str(item_id),
        title=str(fields.get("System.Title", "")),
        work_item_type=fields.get("System.WorkItemType"),
        state=fields.get("System.State"),
        priority=str(priority) if priority is not None else None,
        area_path=fields.get("System.AreaPath"),
        changed_date=fields.get("System.ChangedDate"),
        revision=fields.get("System.Rev"),
        links=links,
    )


async def get_linked_stories_and_bugs(
    project: str, item: WorkItemFull
) -> Tuple[List[WorkItemFull], List[WorkItemFull]]:
    """
    Resolves a work item's relation links to actual linked User Story and Bug
    work items (fetching each target directly to learn its type), for use as
    risk-scoring context. Skips relations with no parseable target id (e.g.
    links to non-work-item artifacts like commits/attachments) and silently
    drops any target that fails to fetch (already-broken link - the
    traceability flow handles broken-link *reporting*, this helper just
    doesn't let one bad link blow up a risk-scoring pass).
    """
    stories: List[WorkItemFull] = []
    bugs: List[WorkItemFull] = []
    for link in item.links:
        if not link.target_id:
            continue
        try:
            target = await get_work_item_full(project, link.target_id)
        except Exception:
            continue
        if target.work_item_type == "User Story":
            stories.append(target)
        elif target.work_item_type == "Bug":
            bugs.append(target)
    return stories, bugs


async def check_work_item_exists(project: str, work_item_id: str) -> bool:
    """Cheap existence probe (single field) used by the traceability flow to
    tell a genuinely broken link apart from a link that's merely out of this
    project's scan scope (e.g. points at a Task, which this project doesn't
    otherwise fetch)."""
    try:
        await call_ado_tool(
            "wit_work_item",
            {"action": "get", "project": project, "id": int(work_item_id), "fields": ["System.Id"]},
        )
        return True
    except Exception:
        return False