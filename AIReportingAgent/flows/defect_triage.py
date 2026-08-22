"""
Flow 1 - AI Defect Triage & Cleanup.

Orchestration: fetch bugs directly from ADO (deterministic) -> compute exact
SAP-key duplicate clusters in code (deterministic, no judgment needed) ->
hand the full bug list as plain text to the triage LLM agent for
near-duplicate detection and routing suggestions (genuine judgment) ->
display -> optional save.
"""
from collections import defaultdict
from typing import List

from rich.table import Table
from rich import box

from agents import ado_actions_agent, defect_triage_agent
from external_data.loader import write_report
from models.ado_common import BugInfo
from models.defect_triage import ExactKeyCluster, TriageResult
from ui.console_ui import console, print_header, print_error, print_info, spinner, confirm

OPEN_STATES = {"New", "Active"}


def _exact_key_clusters(bugs: List[BugInfo]) -> List[ExactKeyCluster]:
    by_key = defaultdict(list)
    for b in bugs:
        key = (b.sap_transaction or "", b.sap_message or "", b.sap_transport or "")
        if any(key):
            by_key[key].append(b)
    clusters = []
    for (txn, msg, transport), group in by_key.items():
        if len(group) > 1:
            clusters.append(ExactKeyCluster(
                member_ids=sorted(b.id for b in group),
                sap_transaction=txn or None,
                sap_message=msg or None,
                sap_transport=transport or None,
            ))
    return clusters


def _bugs_to_plain_text(bugs: List[BugInfo]) -> str:
    lines = []
    for b in bugs:
        lines.append(
            f"- id={b.id} | title=\"{b.title}\" | state={b.state} | severity={b.severity or 'none'} | "
            f"area_path={b.area_path or 'none'} | assigned_to={b.assigned_to or 'none'} | "
            f"tags={b.tags or 'none'} | sap_transaction={b.sap_transaction or 'none'} | "
            f"sap_message={b.sap_message or 'none'} | transport={b.sap_transport or 'none'}\n"
            f"  repro_steps: {(b.repro_steps or 'none')[:400]}"
        )
    return "\n".join(lines)


def _print_exact_clusters(clusters: List[ExactKeyCluster]) -> None:
    if not clusters:
        print_info("No exact SAP-key duplicate clusters found.")
        return
    table = Table(title="Exact duplicate clusters (same SAP Transaction+Message+Transport)",
                   box=box.SIMPLE_HEAVY, border_style="blue", header_style="bold blue")
    table.add_column("Bug IDs")
    table.add_column("SAP Transaction")
    table.add_column("SAP Message")
    table.add_column("Transport")
    for c in clusters:
        table.add_row(", ".join(c.member_ids), c.sap_transaction or "-", c.sap_message or "-", c.sap_transport or "-")
    console.print(table)


def _print_near_duplicates(result: TriageResult) -> None:
    if not result.near_duplicates:
        print_info("No near-duplicate clusters identified by the LLM pass.")
        return
    table = Table(title="Near-duplicate clusters (LLM judgment)",
                   box=box.SIMPLE_HEAVY, border_style="magenta", header_style="bold magenta")
    table.add_column("Bug IDs")
    table.add_column("Confidence")
    table.add_column("Reason")
    for c in result.near_duplicates:
        table.add_row(", ".join(c.member_ids), c.confidence, c.reason)
    console.print(table)


def _print_routing(result: TriageResult) -> None:
    if not result.routing_suggestions:
        print_info("No routing suggestions - all bugs already have severity/component/owner set.")
        return
    table = Table(title="Routing suggestions", box=box.SIMPLE_HEAVY, border_style="green", header_style="bold green")
    table.add_column("Bug ID")
    table.add_column("Severity")
    table.add_column("Component")
    table.add_column("Owner")
    table.add_column("Rationale")
    for s in result.routing_suggestions:
        table.add_row(s.bug_id, s.suggested_severity or "-", s.suggested_component or "-",
                       s.suggested_owner or "-", s.rationale)
    console.print(table)


def _report_markdown(bugs, exact_clusters, result: TriageResult) -> str:
    lines = ["# Defect Triage & Cleanup - Report", "", f"Bugs analysed: {len(bugs)}", ""]
    lines.append("## Exact duplicate clusters (SAP key match)")
    for c in exact_clusters:
        lines.append(f"- {', '.join(c.member_ids)} — Transaction={c.sap_transaction or '-'}, "
                      f"Message={c.sap_message or '-'}, Transport={c.sap_transport or '-'}")
    if not exact_clusters:
        lines.append("_None found._")
    lines.append("")
    lines.append("## Near-duplicate clusters (LLM judgment)")
    for c in result.near_duplicates:
        lines.append(f"- {', '.join(c.member_ids)} [{c.confidence}] — {c.reason}")
    if not result.near_duplicates:
        lines.append("_None found._")
    lines.append("")
    lines.append("## Routing suggestions")
    for s in result.routing_suggestions:
        lines.append(f"- {s.bug_id}: severity={s.suggested_severity or '-'}, "
                      f"component={s.suggested_component or '-'}, owner={s.suggested_owner or '-'} — {s.rationale}")
    if not result.routing_suggestions:
        lines.append("_None needed._")
    return "\n".join(lines)


async def run(project: str) -> None:
    print_header("AI Defect Triage & Cleanup")
    try:
        with spinner("Fetching bugs from Azure DevOps..."):
            bug_list = await ado_actions_agent.list_bugs(project)
    except Exception as exc:  # noqa: BLE001
        print_error(f"Could not fetch bugs from ADO: {exc}")
        return

    bugs = bug_list.bugs
    if not bugs:
        print_info("No bugs found for this project.")
        return

    exact_clusters = _exact_key_clusters(bugs)
    _print_exact_clusters(exact_clusters)

    with spinner("Analysing for near-duplicates and routing suggestions (Gemini)..."):
        try:
            result = await defect_triage_agent.analyse_bugs(_bugs_to_plain_text(bugs))
        except Exception as exc:  # noqa: BLE001
            print_error(f"LLM analysis failed: {exc}")
            return

    _print_near_duplicates(result)
    _print_routing(result)

    if confirm("Save this report to output/01_defect_triage.md?"):
        path = write_report("01_defect_triage.md", _report_markdown(bugs, exact_clusters, result))
        console.print(f"[dim]Saved to {path}[/dim]")