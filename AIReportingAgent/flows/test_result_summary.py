"""
Flow 3 - Test-Result Summarisation.

Ask the user to choose a project and an ADO test run, fetch that run's test
results and linked defects, calculate fixed summary facts, and ask the LLM to
write the status narrative.
"""
from collections import Counter, defaultdict

from rich import box
from rich.table import Table

from agents import ado_actions_agent, test_result_summary_agent
from models.ado_common import TestRunInfo
from models.test_result_summary import SummaryNarrative
from ui.console_ui import choose_from_list, confirm, console, print_error, print_header, print_info, spinner

OPEN_STATES = {"New", "Active"}
SEVERITY_ORDER = ["1 - Critical", "2 - High", "3 - Medium", "4 - Low"]


def _rag_status(pass_rate: float, open_by_sev: dict) -> str:
    if open_by_sev.get("1 - Critical") or pass_rate < 80:
        return "RED"
    if pass_rate < 90 or len(open_by_sev.get("2 - High", [])) > 3:
        return "AMBER"
    return "GREEN"


def _outcome_counts(results: list[dict]) -> Counter:
    return Counter(str(result.get("outcome") or "Unknown") for result in results)


def _print_summary(run: TestRunInfo, counts: Counter) -> None:
    console.print(
        f"Selected run: [bold]{run.name}[/bold] (ID {run.id})"
        f" | Status: {run.status or 'n/a'} | Result: {run.result or 'n/a'}"
    )

    console.rule("[bold blue]Test results[/bold blue]", style="blue")
    outcome_table = Table(box=box.SIMPLE_HEAVY, border_style="blue", header_style="bold blue")
    outcome_table.add_column("Outcome")
    outcome_table.add_column("Count")
    for outcome, count in sorted(counts.items()):
        outcome_table.add_row(outcome, str(count))
    console.print(outcome_table)

def _print_open_defects(open_by_sev: dict, defect_ids: list[str]) -> None:
    console.rule("[bold red]Open defects by severity[/bold red]", style="red")
    table = Table(box=box.SIMPLE_HEAVY, border_style="red", header_style="bold red")
    table.add_column("Severity")
    table.add_column("Open count")
    for severity in SEVERITY_ORDER:
        count = len(open_by_sev.get(severity, []))
        if count:
            table.add_row(severity, str(count))
    console.print(table)
    if defect_ids:
        console.print(f"Linked defect IDs: {', '.join(defect_ids)}")


def _facts_text(run: TestRunInfo, rag: str, counts: Counter, defect_ids: list[str], open_by_sev: dict) -> str:
    total = sum(counts.values())
    passed = counts.get("Passed", 0)
    pass_rate = round(100 * passed / total, 1) if total else 0.0
    lines = [
        f"Selected test run: {run.name} (ID {run.id})",
        f"Run status: {run.status or 'n/a'}; run result: {run.result or 'n/a'}",
        f"RAG status: {rag}",
        f"Results: {total} total, {passed} passed, {counts.get('Failed', 0)} failed, "
        f"{counts.get('Blocked', 0)} blocked, {counts.get('Aborted', 0)} aborted, overall pass rate {pass_rate}%",
    ]
    if defect_ids:
        lines.append(f"Linked defect IDs (CSV): {', '.join(defect_ids)}")
    else:
        lines.append("Linked defect IDs: none")
    lines.append("Open defects by severity:")
    for severity in SEVERITY_ORDER:
        count = len(open_by_sev.get(severity, []))
        if count:
            lines.append(f"  - {severity}: {count}")
    return "\n".join(lines)


def _report_markdown(run: TestRunInfo, rag: str, narrative: SummaryNarrative, counts: Counter,
                    defect_ids: list[str], open_by_sev: dict) -> str:
    total = sum(counts.values())
    passed = counts.get("Passed", 0)
    pass_rate = round(100 * passed / total, 1) if total else 0.0
    lines = ["# Test-Result Summary", "", f"Selected run: {run.name} (ID {run.id})",
             f"**{rag}** | {passed}/{total} passed ({pass_rate}%)", "", narrative.narrative, "",
             f"**Top risk:** {narrative.top_risk}", "", "## Results by outcome"]
    lines.extend(f"- {outcome}: {count}" for outcome, count in sorted(counts.items()))
    lines += ["", f"Linked defect IDs: {', '.join(defect_ids) if defect_ids else 'None'}",
              "", "## Open defects by severity"]
    for severity in SEVERITY_ORDER:
        count = len(open_by_sev.get(severity, []))
        if count:
            lines.append(f"- {severity}: {count}")
    return "\n".join(lines)


async def run(project: str) -> None:
    print_header("Test-Result Summarisation")
    try:
        with spinner("Fetching recent test runs from Azure DevOps..."):
            run_list = await ado_actions_agent.list_test_runs(project)
    except Exception as exc:  # noqa: BLE001
        print_error(f"Could not fetch test runs from ADO: {exc}")
        return

    if not run_list.test_runs:
        print_info("No test runs were found for this project.")
        return

    selected_run = choose_from_list(run_list.test_runs, "test run")
    try:
        with spinner("Fetching the selected test run and its linked defects from Azure DevOps..."):
            results = await ado_actions_agent.get_test_run_results(project, selected_run.id)
            bug_list = await ado_actions_agent.get_test_run_defects(project, selected_run.id, results)
    except Exception as exc:  # noqa: BLE001
        print_error(f"Could not fetch the selected test run: {exc}")
        return

    open_by_sev = defaultdict(list)
    for bug in bug_list.bugs:
        if bug.state in OPEN_STATES:
            open_by_sev[bug.severity or "Unspecified"].append(bug)

    counts = _outcome_counts(results)
    total = sum(counts.values())
    pass_rate = round(100 * counts.get("Passed", 0) / total, 1) if total else 0.0
    rag = _rag_status(pass_rate, open_by_sev)

    defect_ids = sorted({bug.id for bug in bug_list.bugs}, key=lambda defect_id: int(defect_id))
    _print_summary(selected_run, counts)
    _print_open_defects(open_by_sev, defect_ids)
    console.print(f"\n[bold]RAG status: {rag}[/bold]  |  Test results: {total}  |  Linked defects: {len(bug_list.bugs)}")

    with spinner("Writing the test-run summary (Gemini)..."):
        try:
            narrative = await test_result_summary_agent.write_narrative(
                _facts_text(selected_run, rag, counts, defect_ids, open_by_sev)
            )
        except Exception as exc:  # noqa: BLE001
            print_error(f"LLM narrative generation failed: {exc}")
            return

    console.rule("[bold green]Narrative[/bold green]", style="green")
    console.print(narrative.narrative)
    console.rule("[bold red]Top risk[/bold red]", style="red")
    console.print(narrative.top_risk)

    if confirm("Save this report to output/03_test_result_summary.md?"):
        from external_data.loader import write_report

        path = write_report("03_test_result_summary.md", _report_markdown(
            selected_run, rag, narrative, counts, defect_ids, open_by_sev
        ))
        console.print(f"[dim]Saved to {path}[/dim]")