"""
Flow 3 - Automated Test-Result Summarisation.

Orchestration: fetch open bugs from ADO (deterministic) + read
Detailed_execution_results.csv/Run_trend.csv from disk (deterministic,
Tosca artefacts) -> roll up pass rate by module, open defects by severity,
blockers, and a RAG status in code (all deterministic - no judgment needed)
-> hand the rolled-up facts to the narrative LLM agent to phrase as a short
status update (genuine judgment: what to say and how) -> display -> save.
"""
from collections import defaultdict, Counter
from typing import List

from rich.table import Table
from rich import box

from agents import ado_actions_agent, test_result_summary_agent
from external_data import loader
from models.test_result_summary import ModuleStats, SeverityCount, SummaryNarrative
from ui.console_ui import console, print_header, print_error, print_info, spinner, confirm

OPEN_STATES = {"New", "Active"}
SEVERITY_ORDER = ["1 - Critical", "2 - High", "3 - Medium", "4 - Low"]


def _module_stats(detailed_rows) -> List[ModuleStats]:
    by_module = defaultdict(Counter)
    for row in detailed_rows:
        by_module[row.get("module", "n/a")][row.get("status", "Unknown")] += 1
    stats = []
    for module, counts in by_module.items():
        total = sum(counts.values())
        passed = counts.get("Passed", 0)
        stats.append(ModuleStats(module=module, total=total, passed=passed,
                                  pass_rate_pct=round(100 * passed / total, 1) if total else 0.0))
    return sorted(stats, key=lambda s: s.module)


def _rag_status(latest: dict, open_by_sev: dict) -> str:
    if not latest:
        return "GREY - no run data"
    pass_rate = float(latest.get("pass_rate_pct", 0))
    critical_open = len(open_by_sev.get("1 - Critical", []))
    if critical_open > 0 or pass_rate < 80:
        return "RED"
    if pass_rate < 90 or len(open_by_sev.get("2 - High", [])) > 3:
        return "AMBER"
    return "GREEN"


def _print_module_table(stats: List[ModuleStats]) -> None:
    table = Table(title="Pass rate by module", box=box.SIMPLE_HEAVY, border_style="blue", header_style="bold blue")
    table.add_column("Module")
    table.add_column("Passed/Total")
    table.add_column("Pass rate %")
    for s in stats:
        table.add_row(s.module, f"{s.passed}/{s.total}", str(s.pass_rate_pct))
    console.print(table)


def _print_open_defects(open_by_sev: dict) -> None:
    table = Table(title="Open defects by severity", box=box.SIMPLE_HEAVY, border_style="red", header_style="bold red")
    table.add_column("Severity")
    table.add_column("Open count")
    for sev in SEVERITY_ORDER:
        items = open_by_sev.get(sev, [])
        if items:
            table.add_row(sev, str(len(items)))
    console.print(table)


def _facts_text(rag, latest, trend, module_stats, open_by_sev, blocker_count) -> str:
    lines = [
        f"RAG status: {rag}",
        f"Latest run: {latest.get('run_id', 'n/a') if latest else 'n/a'}, pass rate {latest.get('pass_rate_pct', 'n/a') if latest else 'n/a'}%",
        f"Pass-rate trend (oldest to newest): {[row.get('pass_rate_pct') for row in trend]}",
        "Pass rate by module:",
    ]
    for s in module_stats:
        lines.append(f"  - {s.module}: {s.passed}/{s.total} ({s.pass_rate_pct}%)")
    lines.append("Open defects by severity:")
    for sev in SEVERITY_ORDER:
        count = len(open_by_sev.get(sev, []))
        if count:
            lines.append(f"  - {sev}: {count}")
    lines.append(f"Blocked test cases: {blocker_count}")
    return "\n".join(lines)


async def run(project: str) -> None:
    print_header("Test-Result Summarisation")
    try:
        with spinner("Fetching bugs from Azure DevOps..."):
            bug_list = await ado_actions_agent.list_bugs(project)
        detailed = loader.read_csv("detailed_results")
        trend = loader.read_csv("run_trend")
    except FileNotFoundError as exc:
        print_error(str(exc))
        return
    except Exception as exc:  # noqa: BLE001
        print_error(f"Could not fetch bugs from ADO: {exc}")
        return

    open_by_sev = defaultdict(list)
    for b in bug_list.bugs:
        if b.state in OPEN_STATES:
            open_by_sev[b.severity or "Unspecified"].append(b)

    module_stats = _module_stats(detailed)
    latest = trend[-1] if trend else {}
    rag = _rag_status(latest, open_by_sev)
    blockers = [r for r in detailed if r.get("status") == "Blocked"]

    _print_module_table(module_stats)
    _print_open_defects(open_by_sev)
    console.print(f"\n[bold]RAG status: {rag}[/bold]  |  Blocked test cases: {len(blockers)}")

    facts_text = _facts_text(rag, latest, trend, module_stats, open_by_sev, len(blockers))

    with spinner("Writing status narrative (Gemini)..."):
        try:
            narrative: SummaryNarrative = await test_result_summary_agent.write_narrative(facts_text)
        except Exception as exc:  # noqa: BLE001
            print_error(f"LLM narrative generation failed: {exc}")
            return

    console.print(f"\n[bold]Narrative:[/bold] {narrative.narrative}")
    console.print(f"[bold]Top risk:[/bold] {narrative.top_risk}")

    if confirm("Save this report to output/03_test_result_summary.md?"):
        lines = ["# Test-Result Summary", "", f"**{rag}**", "", narrative.narrative, "",
                  f"**Top risk:** {narrative.top_risk}", "", "## Pass rate by module"]
        for s in module_stats:
            lines.append(f"- {s.module}: {s.passed}/{s.total} ({s.pass_rate_pct}%)")
        lines.append("")
        lines.append("## Open defects by severity")
        for sev in SEVERITY_ORDER:
            count = len(open_by_sev.get(sev, []))
            if count:
                lines.append(f"- {sev}: {count}")
        path = loader.write_report("03_test_result_summary.md", "\n".join(lines))
        console.print(f"[dim]Saved to {path}[/dim]")