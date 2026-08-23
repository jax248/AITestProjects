"""
Flow 4 - ADO Data Validation Agent.

This flow is intentionally deterministic end-to-end - no LLM call. Per the
baseline's core architectural principle, an LLM is used only for parts that
genuinely need judgment; checking whether a required field is populated,
whether a link exists, or whether a date is stale is a fixed rule, not a
judgment call. See ado_agent_baseline_context.md.

Data: bugs + test cases fetched live from ADO (agents/ado_actions_agent.py);
Detailed_execution_results.csv read from disk for R5 (test pass history has
no ADO equivalent - it's a Tosca execution artefact).

Rules R2/R3/R9 depend on work item link data (Linked Test Case / Linked
Requirement / Duplicate Of) which ado_actions_agent's `_extract_linked_id`
sources from a `relations` key on get_batch results - NOT part of the
confirmed tool schema in the baseline context doc. If your live server
doesn't return relations that way, these three rules will show 0 exceptions
even where real ones exist - check with debug_list_tools.py / a raw `get`
call before trusting their results, and see README.md.
"""
from collections import defaultdict, Counter
from datetime import datetime

from rich.table import Table
from rich import box

from agents import ado_actions_agent
from config import settings
from external_data import loader
from models.ado_common import BugInfo, TestCaseInfo
from ui.console_ui import console, print_header, print_error, print_info, spinner, confirm

MANDATORY_BUG_FIELDS = ["title", "assigned_to", "area_path", "severity"]
RESOLVED_STATES = {"Resolved", "Closed"}


def check_r1_mandatory_fields(bugs, test_cases):
    exceptions = []
    for b in bugs:
        missing = [f for f in MANDATORY_BUG_FIELDS if not getattr(b, f)]
        if missing:
            exceptions.append((b.id, "R1", f"Missing field(s): {', '.join(missing)}", f"Populate {', '.join(missing)}"))
    for t in test_cases:
        missing = [f for f in ("title", "area_path") if not getattr(t, f)]
        if missing:
            exceptions.append((t.id, "R1", f"Missing field(s): {', '.join(missing)}", f"Populate {', '.join(missing)}"))
    return exceptions


def check_r2_traceability(bugs):
    return [
        (b.id, "R2", "Bug missing Linked Test Case and/or Linked Requirement", "Link bug to originating test case/requirement")
        for b in bugs if not b.linked_test_case_id or not b.linked_requirement_id
    ]


def check_r3_requirement_coverage(test_cases):
    return [
        (t.id, "R3", "Test case missing Linked Requirement", "Link test case to requirement")
        for t in test_cases if not t.linked_requirement_id
    ]


def check_r4_resolution_completeness(bugs):
    return [
        (b.id, "R4", "Resolved/Closed bug missing Resolved Reason", "Add resolution reason before closing")
        for b in bugs if b.state in RESOLVED_STATES and not b.resolved_reason
    ]


def check_r5_state_vs_test_result(bugs, test_cases, detailed_rows, min_consecutive_passes):
    """Joins bug -> linked ADO test case -> that test case's Tosca tcid
    (parsed from its System.Tags "tosca-tcid:" token, see TAG_PREFIXES in
    agents/ado_actions_agent.py) -> execution history. Without that tag on
    the ADO test case, there's no reliable way to connect an ADO work item ID
    to a Tosca tcid like "TC-SD-0032", so those bugs are silently skipped
    rather than guessed at."""
    exceptions = []
    tc_by_id = {t.id: t for t in test_cases}
    history = defaultdict(list)
    for row in detailed_rows:
        history[row.get("tcid")].append((row.get("run_date"), row.get("run_id"), row.get("status")))

    for b in bugs:
        if b.state not in ("New", "Active") or not b.linked_test_case_id:
            continue
        tc = tc_by_id.get(b.linked_test_case_id)
        tcid = tc.tosca_tcid if tc else None
        if not tcid or tcid not in history:
            continue
        runs = sorted(history[tcid], key=lambda r: (r[0] or "", r[1] or ""))
        if len(runs) < min_consecutive_passes:
            continue
        last_n = runs[-min_consecutive_passes:]
        if all(status == "Passed" for _, _, status in last_n):
            run_ids = ", ".join(r[1] for r in last_n)
            exceptions.append((b.id, "R5", f"Bug is {b.state} but linked test case {tcid} passed the last "
                                f"{min_consecutive_passes} run(s) ({run_ids})",
                                "Re-verify and resolve/close the bug, or record why it's still open"))
    return exceptions


def check_r6_staleness(bugs, staleness_days):
    exceptions = []
    now = datetime.now()
    for b in bugs:
        if b.state not in ("New", "Active"):
            continue
        changed = loader.parse_date(b.changed_date)
        if changed and loader.business_days_between(changed, now) > staleness_days:
            exceptions.append((b.id, "R6", f"No update in > {staleness_days} business days (last change {b.changed_date})",
                                "Owner to update or reassign"))
    return exceptions


def check_r7_area_path_consistency(bugs, test_cases):
    tc_by_id = {t.id: t for t in test_cases}
    exceptions = []
    for b in bugs:
        if not b.linked_test_case_id or b.linked_test_case_id not in tc_by_id:
            continue
        tc_area = tc_by_id[b.linked_test_case_id].area_path
        if tc_area and b.area_path and tc_area != b.area_path:
            exceptions.append((b.id, "R7", f"Bug Area Path '{b.area_path}' does not match linked test case "
                                f"{b.linked_test_case_id}'s Area Path '{tc_area}'",
                                f"Correct bug Area Path to '{tc_area}' (or fix the link if it's wrong)"))
    return exceptions


def check_r8_automation_link(test_cases):
    exceptions = []
    for t in test_cases:
        tags = (t.tags or "").lower()
        if "regression" in tags and not t.automation_status:
            exceptions.append((t.id, "R8", "Regression-tagged test case has no Automation Status set",
                                "Set Automation Status (Automated / Not Automated / In Progress)"))
    return exceptions


def check_r9_duplicate_hygiene(bugs):
    return [
        (b.id, "R9", f"Marked Duplicate Of {b.duplicate_of_id} but still {b.state}", "Close as Duplicate")
        for b in bugs if b.duplicate_of_id and b.state not in ("Closed", "Resolved")
    ]


def check_r10_sap_key_completeness(bugs):
    functional_suffixes = ("\\FI", "\\SD", "\\MM", "\\Interfaces")
    exceptions = []
    for b in bugs:
        area = b.area_path or ""
        if any(area.endswith(s) for s in functional_suffixes):
            if not b.sap_transaction or not b.sap_message:
                exceptions.append((b.id, "R10", "Functional-area bug missing SAP Transaction/SAP Message",
                                    "Populate SAP Transaction/Message from repro steps"))
    return exceptions


def _print_report(exceptions, bug_count, tc_count):
    counts = Counter(rule for _, rule, _, _ in exceptions)
    console.print(f"Work items checked: {bug_count} bugs, {tc_count} test cases")
    console.print(f"Exceptions found: {len(exceptions)}\n")

    summary = Table(title="Exceptions by rule", box=box.SIMPLE, border_style="dim")
    summary.add_column("Rule")
    summary.add_column("Count")
    for rid in [f"R{i}" for i in range(1, 11)]:
        summary.add_row(rid, str(counts.get(rid, 0)))
    console.print(summary)

    if not exceptions:
        print_info("No exceptions found.")
        return

    table = Table(title="Exception detail", box=box.SIMPLE_HEAVY, border_style="red", header_style="bold red", show_lines=True)
    table.add_column("Item")
    table.add_column("Rule")
    table.add_column("Issue")
    table.add_column("Suggested fix")
    for item_id, rule, issue, fix in sorted(exceptions, key=lambda e: (e[1], e[0])):
        table.add_row(str(item_id), rule, issue, fix)
    console.print(table)


def _report_markdown(exceptions, bug_count, tc_count) -> str:
    counts = Counter(rule for _, rule, _, _ in exceptions)
    lines = ["# ADO Data Validation - Exception Report", "",
             f"Work items checked: {bug_count} bugs, {tc_count} test cases",
             f"Exceptions found: {len(exceptions)}", "", "## Exceptions by rule"]
    for rid in [f"R{i}" for i in range(1, 11)]:
        lines.append(f"- {rid}: {counts.get(rid, 0)}")
    lines += ["", "## Detail", "| Item | Rule | Issue | Suggested fix |", "|---|---|---|---|"]
    for item_id, rule, issue, fix in sorted(exceptions, key=lambda e: (e[1], e[0])):
        lines.append(f"| {item_id} | {rule} | {issue} | {fix} |")
    if not exceptions:
        lines.append("_No exceptions found._")
    return "\n".join(lines)


async def run(project: str) -> None:
    print_header("ADO Data Validation (rules R1-R10)")
    try:
        with spinner("Fetching bugs and test cases from Azure DevOps..."):
            bug_list = await ado_actions_agent.list_bugs(project)
            tc_list = await ado_actions_agent.list_test_cases(project)
        detailed_rows = loader.read_csv("detailed_results")
    except FileNotFoundError as exc:
        print_error(str(exc))
        return
    except Exception as exc:  # noqa: BLE001
        print_error(f"Could not fetch from ADO: {exc}")
        return

    bugs, test_cases = bug_list.bugs, tc_list.test_cases

    exceptions = []
    exceptions += check_r1_mandatory_fields(bugs, test_cases)
    exceptions += check_r2_traceability(bugs)
    exceptions += check_r3_requirement_coverage(test_cases)
    exceptions += check_r4_resolution_completeness(bugs)
    exceptions += check_r5_state_vs_test_result(bugs, test_cases, detailed_rows, settings.app.consecutive_passes_for_r5)
    exceptions += check_r6_staleness(bugs, settings.app.staleness_business_days)
    exceptions += check_r7_area_path_consistency(bugs, test_cases)
    exceptions += check_r8_automation_link(test_cases)
    exceptions += check_r9_duplicate_hygiene(bugs)
    exceptions += check_r10_sap_key_completeness(bugs)

    _print_report(exceptions, len(bugs), len(test_cases))

    if confirm("Save this report to output/04_ado_data_validation.md?"):
        path = loader.write_report("04_ado_data_validation.md", _report_markdown(exceptions, len(bugs), len(test_cases)))
        console.print(f"[dim]Saved to {path}[/dim]")