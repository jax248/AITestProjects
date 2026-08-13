"""
Flow 3 - Risk-Based Prioritization Assistant. Read-only, display-first: fetches
test cases in the chosen plan/suite (or the whole project if the picker is
skipped), plus each one's linked user stories (business-criticality signal),
linked bugs (defect history), and changed-date/revision-count (a rough
"recently/heavily edited = more volatile = riskier" proxy) - all via direct
ADO calls - then hands the combined context to risk_agent for relative
scoring in a single call. Nothing is written back to ADO.
"""

from typing import Dict, List, Tuple

from agents import ado_actions_agent
from agents.risk_agent import rank_by_risk
from flows import csv_export
from flows.ui_helpers import choose_from_list
from models.ado_test_common import TestCaseInfo, TestCaseList
from models.risk import RiskScoredItem


async def run() -> None:
    print("\n--- Risk-Based Prioritization Assistant ---\n")

    projects = await ado_actions_agent.list_projects()
    if not projects.projects:
        print("No projects found.")
        return
    project = choose_from_list(projects.projects, "project")

    test_cases = await _select_test_cases(project.name)
    if not test_cases.cases:
        print("No test cases found to rank.")
        return

    print(f"\nFetching context for {len(test_cases.cases)} test case(s)...")
    context_text, priority_by_id = await _build_risk_context(project.name, test_cases.cases)

    print("Scoring risk...")
    assessment = await rank_by_risk(context_text)

    ranked = sorted(assessment.items, key=lambda i: i.risk_score, reverse=True)
    _display(ranked, priority_by_id)
    _maybe_export_csv(ranked, priority_by_id)


async def _select_test_cases(project: str) -> TestCaseList:
    """Plan/suite picker, reusing the Flow-1 (baseline) plan/suite pattern -
    scans the whole project by default if the plan (or suite) picker is
    skipped, per the spec for this flow."""
    plans = await ado_actions_agent.list_test_plans(project)
    if not plans.plans:
        print("No test plans found in this project.")
        return TestCaseList(cases=[])

    plan = choose_from_list(plans.plans, "test plan", allow_skip=True)
    if plan is None:
        print("\nNo plan selected - scanning all test cases across all plans/suites in the project.")
        return await ado_actions_agent.list_all_test_cases(project)

    suites = await ado_actions_agent.list_test_suites(project, plan.id)
    if not suites.suites:
        print("No suites found in this plan.")
        return TestCaseList(cases=[])

    suite = choose_from_list(suites.suites, "test suite", allow_skip=True)
    if suite is not None:
        return await ado_actions_agent.list_test_cases(project, plan.id, suite.id)

    print("\nNo suite selected - scanning all suites in this plan.")
    combined: List[TestCaseInfo] = []
    seen_ids = set()
    for s in suites.suites:
        cases = await ado_actions_agent.list_test_cases(project, plan.id, s.id)
        for c in cases.cases:
            if c.id not in seen_ids:
                seen_ids.add(c.id)
                combined.append(c)
    return TestCaseList(cases=combined)


async def _build_risk_context(project: str, cases: List[TestCaseInfo]) -> Tuple[str, Dict[str, str]]:
    """
    Builds one combined plain-text block covering every test case's own
    detail, its linked user stories (priority/description signal) and linked
    bugs (defect history), plus changed-date/revision-count - all fetched
    directly, handed to the LLM as read-only context so it can score and
    rank relative risk in a single call (ranking needs to see every item at
    once to differentiate scores meaningfully).

    Also returns a plain id -> priority map straight from our own fetched
    data (not the LLM's output), so the flow can show each test case's real
    priority as its own column without relying on the model to echo it back.
    """
    total = len(cases)
    blocks = []
    priority_by_id: Dict[str, str] = {}
    for idx, case in enumerate(cases, start=1):
        print(f"  [{idx}/{total}] Fetching #{case.id} {case.name} ...")
        item = await ado_actions_agent.get_work_item_full(project, case.id)
        priority_by_id[item.id] = item.priority or "unknown"
        linked_stories, linked_bugs = await ado_actions_agent.get_linked_stories_and_bugs(project, item)

        lines = [
            f"Test Case #{item.id}: {item.title}",
            f"  State: {item.state or 'unknown'} | Priority: {item.priority or 'unknown'}",
            f"  Last changed: {item.changed_date or 'unknown'} | "
            f"Revision count: {item.revision if item.revision is not None else 'unknown'}",
        ]

        if linked_stories:
            lines.append("  Linked user stories:")
            for s in linked_stories:
                lines.append(
                    f"    - #{s.id} {s.title} (priority: {s.priority or 'unknown'}, "
                    f"changed: {s.changed_date or 'unknown'}, "
                    f"revisions: {s.revision if s.revision is not None else 'unknown'})"
                )
        else:
            lines.append("  Linked user stories: none found")

        if linked_bugs:
            lines.append(f"  Linked bugs ({len(linked_bugs)}):")
            for b in linked_bugs:
                lines.append(f"    - #{b.id} {b.title} (state: {b.state or 'unknown'})")
        else:
            lines.append("  Linked bugs: none found")

        blocks.append("\n".join(lines))

    return "\n\n".join(blocks), priority_by_id


def _display(ranked: List[RiskScoredItem], priority_by_id: Dict[str, str]) -> None:
    print("\n=== Risk-Ranked Test Cases (highest risk first) ===\n")
    if not ranked:
        print("No ranking produced.")
        return

    print(f"{'Risk':<6} {'Priority':<10} {'Title':<55} Rationale")
    print("-" * 110)
    for item in ranked:
        title = item.title if len(item.title) <= 52 else item.title[:52] + "..."
        priority = priority_by_id.get(item.id, "unknown")
        print(f"{item.risk_score:<6} {priority:<10} {title:<55} {item.rationale}")


def _maybe_export_csv(ranked: List[RiskScoredItem], priority_by_id: Dict[str, str]) -> None:
    rows = [
        {
            "id": i.id,
            "title": i.title,
            "priority": priority_by_id.get(i.id, "unknown"),
            "risk_score": i.risk_score,
            "rationale": i.rationale,
        }
        for i in ranked
    ]
    csv_export.maybe_export(rows, default_filename="risk_prioritization.csv")