"""
Direct (non-LLM) ADO lookups - project/bug/test-case listing and single work
item detail fetch. These are all deterministic operations with no judgment
involved, so they call the ADO MCP server's tools directly via
ado_mcp/raw_tools.py rather than routing through an LLM agent that has to
decide which tool to call or how to phrase the request. See
ado_agent_baseline_context.md's "Core architectural principle" for why.

list_projects(), list_user_stories(), get_work_item_details() are carried
over from the sibling ADO Test Agent baseline unchanged. list_bugs() and
list_test_cases() are new for Argus, built the same way (wit_query
action=wiql to get IDs, then wit_work_item action=get_batch for field
values) - both confirmed against a live server per
ado_agent_baseline_context.md.

None of these read a project name from config - `project` is a required
parameter on every function here. main.py fetches the live project list via
list_projects() at startup, has the user pick one, and threads that choice
through to every flow so nothing about which ADO project is used is ever
hardcoded.

SAP Transaction / SAP Message / Transport ID / Automation Status / Tosca
Test Case ID are NOT real ADO custom fields - by design, to avoid any ADO
process customisation. They're encoded as "prefix:value" tokens in the
standard System.Tags field (see TAG_PREFIXES + _parse_tag() below), the same
field already used for ordinary tags like "regression" or "flaky". A bug
tagged "regression;sap-txn:VA02;sap-msg:V1 249;transport:HZDK900184" parses
to sap_transaction="VA02", sap_message="V1 249", sap_transport="HZDK900184".
See ado_import/README.md for the full convention and import_ado.ps1 for how
the demo data is tagged this way.

Work item RELATIONS (links to a test case / requirement / duplicate) are not
in the confirmed tool schema in the baseline context doc - only the `fields`
parameter was verified. get_batch results are parsed defensively for a
`relations` key if the live server happens to return one; if it doesn't,
`linked_test_case_id`/`linked_requirement_id` come back None and that's a
known extension point - verify with debug_list_tools.py / a raw `get` call
with relations before relying on it.
"""
from typing import List, Optional

from ado_mcp.raw_tools import call_ado_tool, extract_list
from models.ado_common import (
    BugInfo,
    BugList,
    ProjectInfo,
    ProjectList,
    TestCaseInfo,
    TestCaseList,
    UserStoryInfo,
    UserStoryList,
    WorkItemDetails,
)

BUG_FIELDS = [
    "System.Title",
    "System.State",
    "Microsoft.VSTS.Common.Severity",
    "System.AssignedTo",
    "System.AreaPath",
    "System.Tags",
    "System.CreatedDate",
    "System.ChangedDate",
    "Microsoft.VSTS.Common.ResolvedReason",
    "Microsoft.VSTS.TCM.ReproSteps",
]

TEST_CASE_FIELDS = [
    "System.Title",
    "System.State",
    "System.AreaPath",
    "System.Tags",
]

# The tag-prefix convention used in place of real custom fields. Both sides
# (this parser and import_ado.ps1's tag-builder) must agree on these - if you
# change one, change the other. Tags are semicolon-separated in ADO; each
# tagged value here is "prefix:value" where value may itself contain spaces
# (e.g. "sap-msg:V1 249" is fine) but not a semicolon.
TAG_PREFIXES = {
    "sap_transaction": "sap-txn:",
    "sap_message": "sap-msg:",
    "sap_transport": "transport:",
    "automation_status": "automation:",
    "tosca_tcid": "tosca-tcid:",
}


def _parse_tag(tags: Optional[str], prefix: str) -> Optional[str]:
    """Pulls the value out of a "prefix:value" token in a semicolon-separated
    ADO Tags string. Returns None if no token with that prefix is present."""
    if not tags:
        return None
    for token in tags.split(";"):
        token = token.strip()
        if token.lower().startswith(prefix.lower()):
            return token[len(prefix):].strip() or None
    return None


async def list_projects() -> ProjectList:
    payload = await call_ado_tool("core_list_projects", {})
    items = extract_list(payload, keys=("value", "projects"))
    projects = [
        ProjectInfo(id=str(item.get("id")), name=str(item.get("name")))
        for item in items
        if item.get("id") is not None and item.get("name")
    ]
    return ProjectList(projects=projects)


async def _wiql_ids(project: str, work_item_type: str) -> List[int]:
    wiql = (
        "SELECT [System.Id], [System.Title] FROM WorkItems "
        f"WHERE [System.TeamProject] = '{project}' "
        f"AND [System.WorkItemType] = '{work_item_type}' "
        "ORDER BY [System.Id]"
    )
    query_payload = await call_ado_tool(
        "wit_query", {"action": "wiql", "project": project, "wiql": wiql, "top": 500}
    )
    refs = extract_list(query_payload, keys=("workItems", "value"))
    return [int(ref["id"]) for ref in refs if "id" in ref]


async def _get_batch(project: str, ids: List[int], fields: List[str]) -> List[dict]:
    if not ids:
        return []
    batch_payload = await call_ado_tool(
        "wit_work_item",
        {"action": "get_batch", "project": project, "ids": ids, "fields": fields},
    )
    return extract_list(batch_payload, keys=("value", "workItems"))


def _extract_linked_id(item: dict, relation_name_contains: str) -> Optional[str]:
    """Best-effort: pull a linked work item id out of a `relations` list if
    the live server includes one in get_batch results. See module docstring -
    this is an unconfirmed extension point.

    Substrings used by the callers below, matched against standard ADO
    relation type reference names (case-insensitive) - chosen so a Bug and a
    Test Case never end up sharing the same relation-type family on the same
    work item (that would make single-substring extraction ambiguous, since
    ADO relations are bidirectional and show on both ends):
      - "related"   -> System.LinkTypes.Related-Forward/-Reverse
                        (Bug -> its Test Case)
      - "hierarchy" -> System.LinkTypes.Hierarchy-Forward/-Reverse
                        (Bug's Parent = the Requirement/User Story it affects)
      - "test"      -> Microsoft.VSTS.Common.TestedBy-Forward/-Reverse
                        (Test Case -> the Requirement it verifies)
      - "duplicate" -> System.LinkTypes.Duplicate-Forward/-Reverse
    These are the standard out-of-box ADO link types the import script
    creates - if your project uses different ones, update both the import
    script and the substrings passed below to match.
    """
    relations = item.get("relations") if isinstance(item, dict) else None
    if not isinstance(relations, list):
        return None
    for rel in relations:
        rel_type = str(rel.get("rel", "")).lower()
        url = str(rel.get("url", ""))
        if relation_name_contains.lower() in rel_type and url:
            return url.rstrip("/").split("/")[-1]
    return None


async def list_user_stories(project: str) -> UserStoryList:
    ids = await _wiql_ids(project, "User Story")
    items = await _get_batch(project, ids, ["System.Id", "System.Title"])
    stories = []
    for item in items:
        fields = item.get("fields", {}) if isinstance(item, dict) else {}
        item_id = item.get("id") or fields.get("System.Id")
        title = fields.get("System.Title") or item.get("title")
        if item_id is not None and title:
            stories.append(UserStoryInfo(id=str(item_id), name=str(title)))
    return UserStoryList(stories=stories)


async def list_bugs(project: str) -> BugList:
    ids = await _wiql_ids(project, "Bug")
    items = await _get_batch(project, ids, BUG_FIELDS)

    bugs = []
    for item in items:
        f = item.get("fields", {}) if isinstance(item, dict) else {}
        item_id = item.get("id")
        title = f.get("System.Title")
        if item_id is None or not title:
            continue
        assigned = f.get("System.AssignedTo")
        assigned_name = assigned.get("displayName") if isinstance(assigned, dict) else assigned
        tags = f.get("System.Tags")
        bugs.append(BugInfo(
            id=str(item_id),
            title=str(title),
            state=str(f.get("System.State", "")),
            severity=f.get("Microsoft.VSTS.Common.Severity"),
            assigned_to=assigned_name,
            area_path=f.get("System.AreaPath"),
            tags=tags,
            created_date=f.get("System.CreatedDate"),
            changed_date=f.get("System.ChangedDate"),
            resolved_reason=f.get("Microsoft.VSTS.Common.ResolvedReason"),
            repro_steps=f.get("Microsoft.VSTS.TCM.ReproSteps"),
            sap_transaction=_parse_tag(tags, TAG_PREFIXES["sap_transaction"]),
            sap_message=_parse_tag(tags, TAG_PREFIXES["sap_message"]),
            sap_transport=_parse_tag(tags, TAG_PREFIXES["sap_transport"]),
            linked_test_case_id=_extract_linked_id(item, "related"),
            linked_requirement_id=_extract_linked_id(item, "hierarchy"),
            duplicate_of_id=_extract_linked_id(item, "duplicate"),
        ))
    return BugList(bugs=bugs)


async def list_test_cases(project: str) -> TestCaseList:
    ids = await _wiql_ids(project, "Test Case")
    items = await _get_batch(project, ids, TEST_CASE_FIELDS)

    test_cases = []
    for item in items:
        f = item.get("fields", {}) if isinstance(item, dict) else {}
        item_id = item.get("id")
        title = f.get("System.Title")
        if item_id is None or not title:
            continue
        tags = f.get("System.Tags")
        test_cases.append(TestCaseInfo(
            id=str(item_id),
            title=str(title),
            state=f.get("System.State"),
            area_path=f.get("System.AreaPath"),
            tags=tags,
            automation_status=_parse_tag(tags, TAG_PREFIXES["automation_status"]),
            linked_requirement_id=_extract_linked_id(item, "test"),
            tosca_tcid=_parse_tag(tags, TAG_PREFIXES["tosca_tcid"]),
        ))
    return TestCaseList(test_cases=test_cases)


async def get_work_item_details(project: str, work_item_id: str) -> WorkItemDetails:
    """Fetches a single work item's title/description/acceptance criteria directly -
    used to hand real content to a generation/analysis agent as plain context,
    instead of giving that agent MCP tool access."""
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