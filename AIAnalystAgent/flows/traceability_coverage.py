"""
Flow 4 - Traceability & Coverage Analysis. Read-only, project-wide by nature
(project picker only, per the spec - no plan/suite/story picker beyond that).

This flow does NOT use an LLM agent. Identifying coverage gaps, orphaned test
cases, broken links, and under-tested bug areas is deterministic set/graph
analysis over already-fetched work items and their relation links, not a task
that needs natural-language judgment - so per this project family's core
architectural principle ("the LLM is used only for parts that genuinely need
judgment"), this flow is plain Python end to end.

Coverage/linking heuristics used below (documented since ADO's own relation
type strings for requirement<->test-case links weren't in the confirmed
schema list from the baseline context doc):
  - A user story counts as "covered" / a test case counts as "linked to a
    requirement" if ANY of their relation target ids cross-reference each
    other, regardless of the relation type label - i.e. membership in the
    other collection's id set, not a specific rel string match. More robust
    to relation-type-naming differences across server versions than assuming
    one exact string.
  - A link is "broken" only if its target id resolves to neither a fetched
    user story/test case/bug NOR an existing work item at all (checked via
    check_work_item_exists()) - a link to some other in-scope work item type
    (e.g. a Task) is not flagged as broken, just outside this scan's scope.
  - "Bugs tied to areas with no test coverage" - an AreaPath is "covered" if
    at least one user story in that area has a linked test case; a bug is
    flagged if its AreaPath doesn't equal or fall under any covered area.
"""

from typing import Dict, List, Set, Tuple

from agents import ado_actions_agent
from flows import csv_export
from flows.ui_helpers import choose_from_list
from models.ado_test_common import WorkItemFull, WorkItemLink


async def run() -> None:
    print("\n--- Traceability & Coverage Analysis ---\n")

    projects = await ado_actions_agent.list_projects()
    if not projects.projects:
        print("No projects found.")
        return
    project = choose_from_list(projects.projects, "project")

    print("\nFetching user stories, test cases, and bugs (this scans the whole project)...")
    stories = await ado_actions_agent.list_user_stories(project.name)
    test_cases = await ado_actions_agent.list_all_test_cases(project.name)
    bugs = await ado_actions_agent.list_bugs(project.name)

    print(
        f"Found {len(stories.stories)} user stor{'y' if len(stories.stories) == 1 else 'ies'}, "
        f"{len(test_cases.cases)} test case(s), {len(bugs.bugs)} bug(s). "
        "Fetching link details for each (this can take a while on larger projects)...\n"
    )

    story_full: Dict[str, WorkItemFull] = {}
    for idx, s in enumerate(stories.stories, start=1):
        print(f"  Story  [{idx}/{len(stories.stories)}] #{s.id} {s.name}")
        story_full[s.id] = await ado_actions_agent.get_work_item_full(project.name, s.id)

    case_full: Dict[str, WorkItemFull] = {}
    for idx, c in enumerate(test_cases.cases, start=1):
        print(f"  Case   [{idx}/{len(test_cases.cases)}] #{c.id} {c.name}")
        case_full[c.id] = await ado_actions_agent.get_work_item_full(project.name, c.id)

    bug_full: Dict[str, WorkItemFull] = {}
    for idx, b in enumerate(bugs.bugs, start=1):
        print(f"  Bug    [{idx}/{len(bugs.bugs)}] #{b.id} {b.title}")
        bug_full[b.id] = await ado_actions_agent.get_work_item_full(project.name, b.id)

    story_ids: Set[str] = set(story_full)
    case_ids: Set[str] = set(case_full)
    known_ids: Set[str] = story_ids | case_ids | set(bug_full)

    uncovered_stories = _find_uncovered_stories(story_full, case_ids)
    orphaned_cases = _find_orphaned_cases(case_full, story_ids)
    broken_links = await _find_broken_links(project.name, story_full, case_full, bug_full, known_ids)
    uncovered_bugs = _find_uncovered_bugs(story_full, bug_full, uncovered_stories)

    _display(uncovered_stories, orphaned_cases, broken_links, uncovered_bugs)
    _maybe_export_csv(uncovered_stories, orphaned_cases, broken_links, uncovered_bugs)


def _find_uncovered_stories(
    story_full: Dict[str, WorkItemFull], case_ids: Set[str]
) -> List[WorkItemFull]:
    uncovered = []
    for item in story_full.values():
        linked_ids = {l.target_id for l in item.links if l.target_id}
        if not (linked_ids & case_ids):
            uncovered.append(item)
    return uncovered


def _find_orphaned_cases(
    case_full: Dict[str, WorkItemFull], story_ids: Set[str]
) -> List[WorkItemFull]:
    orphaned = []
    for item in case_full.values():
        linked_ids = {l.target_id for l in item.links if l.target_id}
        if not (linked_ids & story_ids):
            orphaned.append(item)
    return orphaned


async def _find_broken_links(
    project: str,
    story_full: Dict[str, WorkItemFull],
    case_full: Dict[str, WorkItemFull],
    bug_full: Dict[str, WorkItemFull],
    known_ids: Set[str],
) -> List[Tuple[WorkItemFull, WorkItemLink]]:
    broken: List[Tuple[WorkItemFull, WorkItemLink]] = []
    checked: Dict[str, bool] = {}
    all_items = list(story_full.values()) + list(case_full.values()) + list(bug_full.values())

    for item in all_items:
        for link in item.links:
            if not link.target_id or link.target_id in known_ids:
                continue
            if link.target_id not in checked:
                checked[link.target_id] = await ado_actions_agent.check_work_item_exists(
                    project, link.target_id
                )
            if not checked[link.target_id]:
                broken.append((item, link))

    return broken


def _find_uncovered_bugs(
    story_full: Dict[str, WorkItemFull],
    bug_full: Dict[str, WorkItemFull],
    uncovered_stories: List[WorkItemFull],
) -> List[WorkItemFull]:
    uncovered_story_ids = {s.id for s in uncovered_stories}
    covered_areas = {
        item.area_path
        for sid, item in story_full.items()
        if sid not in uncovered_story_ids and item.area_path
    }

    uncovered_bugs = []
    for item in bug_full.values():
        area = item.area_path
        if not area:
            continue
        if not any(area == ca or area.startswith(ca + "\\") for ca in covered_areas):
            uncovered_bugs.append(item)
    return uncovered_bugs


def _display(uncovered_stories, orphaned_cases, broken_links, uncovered_bugs) -> None:
    print("=== Traceability & Coverage Summary ===")
    print(f"  User stories with no linked test case : {len(uncovered_stories)}")
    print(f"  Orphaned test cases (no requirement)   : {len(orphaned_cases)}")
    print(f"  Broken links                           : {len(broken_links)}")
    print(f"  Bugs in areas with no test coverage    : {len(uncovered_bugs)}")

    print("\n--- User stories with no linked test case ---")
    print("  None." if not uncovered_stories else "")
    for item in uncovered_stories:
        print(f"  #{item.id} {item.title}")

    print("\n--- Orphaned test cases (no linked requirement) ---")
    print("  None." if not orphaned_cases else "")
    for item in orphaned_cases:
        print(f"  #{item.id} {item.title}")

    print("\n--- Broken links ---")
    print("  None." if not broken_links else "")
    for item, link in broken_links:
        print(f"  #{item.id} {item.title}  ->  broken link to #{link.target_id} ({link.rel})")

    print("\n--- Bugs tied to areas with no test coverage ---")
    print("  None." if not uncovered_bugs else "")
    for item in uncovered_bugs:
        print(f"  #{item.id} {item.title} (area: {item.area_path})")
    print()


def _maybe_export_csv(uncovered_stories, orphaned_cases, broken_links, uncovered_bugs) -> None:
    rows = []
    for item in uncovered_stories:
        rows.append({"category": "uncovered_user_story", "id": item.id, "title": item.title, "detail": ""})
    for item in orphaned_cases:
        rows.append({"category": "orphaned_test_case", "id": item.id, "title": item.title, "detail": ""})
    for item, link in broken_links:
        rows.append(
            {
                "category": "broken_link",
                "id": item.id,
                "title": item.title,
                "detail": f"broken link to #{link.target_id} ({link.rel})",
            }
        )
    for item in uncovered_bugs:
        rows.append(
            {
                "category": "bug_in_uncovered_area",
                "id": item.id,
                "title": item.title,
                "detail": item.area_path or "",
            }
        )
    csv_export.maybe_export(rows, default_filename="traceability_coverage.csv")