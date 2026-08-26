"""
Flow 4 - ADO Data Quality Details.

Fetches bugs, test cases, comments, and work-item history directly from ADO.
The report is organized around useful work-item details rather than rule IDs
or aggregate counts.
"""
from datetime import datetime, timedelta, timezone
from html import unescape
from typing import Optional
from xml.etree import ElementTree

from rich import box
from rich.table import Table

from agents import ado_actions_agent
from config import settings
from models.ado_common import BugInfo, TestCaseInfo
from ui.console_ui import confirm, console, print_error, print_header, print_info, spinner

OPEN_STATES = {"New", "Active"}
REQUIRED_BUG_FIELDS = {
    "Severity": "severity",
    "Area Path": "area_path",
    "Assigned To": "assigned_to",
}


def _parse_date(value: Optional[str]) -> Optional[datetime]:
    if not value:
        return None
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
        return parsed if parsed.tzinfo else parsed.replace(tzinfo=timezone.utc)
    except (TypeError, ValueError):
        return None


def _read_steps(steps: Optional[str]) -> str:
    """Convert ADO's test-step XML into readable action/expected text."""
    if not steps:
        return "Missing steps and expected results"
    try:
        root = ElementTree.fromstring(steps)
    except ElementTree.ParseError:
        return unescape(steps).strip()

    rendered = []
    for index, step in enumerate(root.findall(".//step"), start=1):
        values = [unescape("".join(node.itertext()).strip()) for node in step.findall(".//parameterizedString")]
        action = values[0] if values else ""
        expected = values[1] if len(values) > 1 else "Missing expected result"
        rendered.append(f"{index}. Action: {action or 'Missing action'} | Expected result: {expected}")
    return "\n".join(rendered) or "Missing steps and expected results"


def _incomplete_test_cases(test_cases: list[TestCaseInfo]) -> list[tuple[str, str]]:
    issues = []
    for test_case in test_cases:
        rendered_steps = _read_steps(test_case.steps)
        missing = []
        if not test_case.title or test_case.title == "(Untitled test case)":
            missing.append("Add a title")
        if not test_case.area_path:
            missing.append("Add an Area Path")
        if not test_case.linked_requirement_id:
            missing.append("Link it to a requirement")
        if not test_case.steps or "Missing action" in rendered_steps or "Missing expected result" in rendered_steps:
            missing.append("Complete the steps and expected results")
        if "regression" in (test_case.tags or "").lower() and not test_case.automation_status:
            missing.append("Set the automation status")
        if missing:
            issues.append((test_case.id, "; ".join(missing)))
    return issues


def _defect_issues(bugs: list[BugInfo]) -> list[tuple[str, str, str, str]]:
    issues = []
    for bug in bugs:
        missing = [label for label, attribute in REQUIRED_BUG_FIELDS.items() if not getattr(bug, attribute)]
        if missing:
            issues.append((bug.id, "Missing fields", ", ".join(missing), bug.state))
        missing_links = []
        if not bug.linked_test_case_id:
            missing_links.append("Linked Test Case")
        if not bug.linked_requirement_id:
            missing_links.append("Linked Requirement")
        if missing_links:
            issues.append((bug.id, "Missing links", ", ".join(missing_links), bug.state))
        if bug.duplicate_of_id and bug.state not in {"Resolved", "Closed"}:
            issues.append((bug.id, "Duplicate link", f"Marked duplicate of {bug.duplicate_of_id} but is {bug.state}", bug.state))
        if bug.state in {"Resolved", "Closed"} and not bug.resolved_reason:
            issues.append((bug.id, "Missing resolution reason", "Add a resolution reason before closing", bug.state))
    return issues


def _test_run_issues(test_runs: list) -> list[tuple[str, str]]:
    issues = []
    now = datetime.now(timezone.utc)
    review_window = timedelta(days=settings.app.staleness_business_days)
    for test_run in test_runs:
        if not test_run.name:
            issues.append((test_run.id, "Give the test run a name"))
        if test_run.status == "Completed" and not test_run.finish_time:
            issues.append((test_run.id, "Completed run has no completion time"))
        if test_run.status in {"InProgress", "NotStarted"} and test_run.start_time:
            started = _parse_date(test_run.start_time)
            if started and now - started > review_window:
                issues.append((test_run.id, "Run has been active for more than the review window"))

        outcome_values = [
            test_run.passed_tests,
            test_run.failed_tests,
            test_run.incomplete_tests,
            test_run.not_applicable_tests,
            test_run.error_tests,
        ]
        if test_run.total_tests is not None and all(value is not None for value in outcome_values):
            outcome_total = sum(outcome_values)
            if outcome_total != test_run.total_tests:
                issues.append((test_run.id, f"Outcome totals ({outcome_total}) do not match total tests ({test_run.total_tests})"))
        if test_run.status == "Completed" and test_run.total_tests == 0:
            issues.append((test_run.id, "Completed run contains no test results"))
    return issues


def _status_changes_without_comment(bug: BugInfo, revisions: list[dict], comments: list[dict], cutoff: datetime) -> list[tuple[str, str, str, str]]:
    comment_dates = [_parse_date(comment.get("createdDate")) for comment in comments]
    comment_dates = [date for date in comment_dates if date]
    issues = []
    for revision in revisions:
        fields = revision.get("fields", {}) if isinstance(revision, dict) else {}
        state_change = fields.get("System.State", {}) if isinstance(fields, dict) else {}
        if not isinstance(state_change, dict) or "newValue" not in state_change:
            continue
        changed_at = _parse_date(
            revision.get("revisedDate")
            or fields.get("System.ChangedDate", {}).get("newValue")
            if isinstance(fields.get("System.ChangedDate", {}), dict)
            else None
        )
        if not changed_at or changed_at < cutoff:
            continue
        has_comment = any(comment_date >= changed_at for comment_date in comment_dates)
        if not has_comment:
            old_state = state_change.get("oldValue") or "blank"
            issues.append((bug.id, f"{old_state} -> {state_change['newValue']}", changed_at.isoformat(), bug.title))
    return issues


def _print_test_case_section(issues: list[tuple[str, str]]) -> None:
    console.rule("[bold cyan]Incomplete test cases[/bold cyan]", style="cyan")
    if not issues:
        print_info("No incomplete test cases found.")
        return
    table = Table(box=box.SIMPLE_HEAVY, border_style="cyan", show_lines=True)
    table.add_column("Test Case ID")
    table.add_column("Issue")
    for item_id, issue in issues:
        table.add_row(item_id, issue)
    console.print(table)


def _print_defect_section(issues: list[tuple[str, str, str, str]]) -> None:
    console.rule("[bold red]Defect details[/bold red]", style="red")
    if not issues:
        print_info("No missing defect fields or links found.")
        return
    table = Table(box=box.SIMPLE_HEAVY, border_style="red", show_lines=True)
    table.add_column("Defect")
    table.add_column("Issue")
    table.add_column("Details")
    table.add_column("Status")
    for defect_id, issue, details, state in issues:
        table.add_row(defect_id, issue, details, state)
    console.print(table)


def _print_status_section(issues: list[tuple[str, str, str, str]]) -> None:
    console.rule("[bold yellow]Recent status changes without comments[/bold yellow]", style="yellow")
    if not issues:
        print_info("No recent status changes without a comment found.")
        return
    table = Table(box=box.SIMPLE_HEAVY, border_style="yellow", show_lines=True)
    table.add_column("Defect")
    table.add_column("Status change")
    table.add_column("Changed at")
    table.add_column("Title")
    for defect_id, change, changed_at, title in issues:
        table.add_row(defect_id, change, changed_at, title)
    console.print(table)


def _print_test_run_section(issues: list[tuple[str, str]]) -> None:
    console.rule("[bold blue]Test run quality[/bold blue]", style="blue")
    if not issues:
        print_info("No test-run quality issues found.")
        return
    table = Table(box=box.SIMPLE_HEAVY, border_style="blue", show_lines=True)
    table.add_column("Test Run ID")
    table.add_column("Issue")
    for run_id, issue in issues:
        table.add_row(run_id, issue)
    console.print(table)


def _report_markdown(test_case_issues, defect_issues, status_issues, test_run_issues) -> str:
    lines = ["# ADO Data Quality Details", "", "## Incomplete test cases"]
    if test_case_issues:
        lines += [f"- {item_id} | {issue}" for item_id, issue in test_case_issues]
    else:
        lines.append("_None found._")
    lines += ["", "## Defect details"]
    if defect_issues:
        lines += [f"- {item_id} | {issue} | {details} | Status: {state}" for item_id, issue, details, state in defect_issues]
    else:
        lines.append("_None found._")
    lines += ["", "## Recent status changes without comments"]
    if status_issues:
        lines += [f"- {item_id} | {change} | {changed_at} | {title}" for item_id, change, changed_at, title in status_issues]
    else:
        lines.append("_None found._")
    lines += ["", "## Test run quality"]
    if test_run_issues:
        lines += [f"- {run_id} | {issue}" for run_id, issue in test_run_issues]
    else:
        lines.append("_None found._")
    return "\n".join(lines)


async def run(project: str) -> None:
    print_header("ADO Data Quality Details")
    try:
        with spinner("Fetching bugs and test cases from Azure DevOps..."):
            bug_list = await ado_actions_agent.list_bugs(project)
            test_case_list = await ado_actions_agent.list_test_cases(project)
            test_run_list = await ado_actions_agent.list_test_runs(project)
    except Exception as exc:  # noqa: BLE001
        print_error(f"Could not fetch from ADO: {exc}")
        return

    bugs, test_cases = bug_list.bugs, test_case_list.test_cases
    cutoff = datetime.now(timezone.utc) - timedelta(days=settings.app.staleness_business_days)
    status_issues = []
    with spinner("Checking recent defect status changes and comments in Azure DevOps..."):
        for bug in bugs:
            revisions = await ado_actions_agent.get_work_item_revisions(project, bug.id)
            comments = await ado_actions_agent.get_work_item_comments(project, bug.id)
            status_issues.extend(_status_changes_without_comment(bug, revisions, comments, cutoff))

    test_case_issues = _incomplete_test_cases(test_cases)
    defect_issues = _defect_issues(bugs)
    test_run_issues = _test_run_issues(test_run_list.test_runs)
    _print_test_case_section(test_case_issues)
    _print_defect_section(defect_issues)
    _print_status_section(status_issues)
    _print_test_run_section(test_run_issues)

    if confirm("Save this report to output/04_ado_data_validation.md?"):
        from external_data.loader import write_report

        path = write_report("04_ado_data_validation.md", _report_markdown(
            test_case_issues, defect_issues, status_issues, test_run_issues
        ))
        console.print(f"[dim]Saved to {path}[/dim]")