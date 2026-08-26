"""
Flow 2 - Automation Report Analysis.

Orchestration: parse JUnit XML + Detailed_execution_results.csv + Run_trend.csv
directly from disk (deterministic - these are Tosca artefacts, not ADO work
items) -> extract per-failure facts in code -> hand them to the report
analysis LLM agent for classification/root-cause/recommendation (genuine
judgment) -> display -> optional save.
"""
from collections import defaultdict
from typing import List

from rich.table import Table
from rich import box

from agents import report_analysis_agent
from external_data import loader
from models.report_analysis import FailureFacts, ReportAnalysisResult
from ui.console_ui import console, print_header, print_error, print_info, spinner, confirm


def _extract(text: str, key: str) -> str:
    if key not in text:
        return ""
    tail = text.split(key, 1)[1]
    return tail.split()[0].strip() if tail.split() else ""


def _build_failure_facts() -> List[FailureFacts]:
    tests = loader.parse_junit_xml()
    detailed = loader.read_csv("detailed_results")

    history_by_tc = defaultdict(list)
    for row in detailed:
        history_by_tc[row.get("tcid")].append(row.get("status"))

    facts = []
    for t in tests:
        if t["status"] != "Failed":
            continue
        tcid = t["name"].split("_", 1)[0]
        detail = t.get("failure_detail") or ""
        facts.append(FailureFacts(
            tcid=tcid,
            name=t["name"],
            suite=t.get("suite"),
            run_id=t.get("run_id"),
            message=t.get("failure_message"),
            failed_object=_extract(detail, "object=") or None,
            sap_message=_extract(detail, "sap_msg=") or None,
            transport=_extract(detail, "transport=") or None,
            linked_defect=_extract(detail, "defect=") or None,
            history_statuses=history_by_tc.get(tcid, []),
        ))
    return facts


def _facts_to_plain_text(facts: List[FailureFacts]) -> str:
    lines = []
    for f in facts:
        lines.append(
            f"- tcid={f.tcid} | test={f.name} | suite={f.suite or 'n/a'} | run={f.run_id or 'n/a'}\n"
            f"  failure_message: {f.message or 'none'}\n"
            f"  failed_object={f.failed_object or 'none'} | sap_message={f.sap_message or 'none'} | "
            f"transport={f.transport or 'none'} | linked_defect={f.linked_defect or 'none'}\n"
            f"  recent_history_statuses: {f.history_statuses or 'none'}"
        )
    return "\n".join(lines)


def _print_trend() -> None:
    trend = loader.read_csv("run_trend")
    if not trend:
        return
    console.rule("[bold blue]Run trend[/bold blue]", style="blue")
    table = Table(box=box.SIMPLE_HEAVY, border_style="blue", header_style="bold blue")
    for col in ("run_id", "run_date", "build", "passed", "failed", "blocked", "error", "pass_rate_pct"):
        table.add_column(col)
    for row in trend:
        table.add_row(*(str(row.get(c, "")) for c in ("run_id", "run_date", "build", "passed", "failed", "blocked", "error", "pass_rate_pct")))
    console.print(table)


def _print_classifications(result: ReportAnalysisResult, facts_by_id: dict) -> None:
    console.rule("[bold magenta]Failure analysis[/bold magenta]", style="magenta")
    table = Table(box=box.SIMPLE_HEAVY, border_style="magenta", header_style="bold magenta", show_lines=True)
    table.add_column("Test")
    table.add_column("Classification")
    table.add_column("Probable cause")
    table.add_column("Recommendation")
    for c in result.classifications:
        f = facts_by_id.get(c.tcid)
        table.add_row(f.name if f else c.tcid, c.classification, c.probable_cause, c.recommendation)
    console.print(table)
    console.rule("[bold green]Run narrative[/bold green]", style="green")
    console.print(result.run_narrative)


def _report_markdown(result: ReportAnalysisResult, facts_by_id: dict) -> str:
    lines = ["# Automation Report Analysis", "", "## Run narrative", result.run_narrative, "", "## Failures"]
    for c in result.classifications:
        f = facts_by_id.get(c.tcid)
        lines.append(f"### {f.name if f else c.tcid} [{c.classification}]")
        lines.append(f"- Probable cause: {c.probable_cause}")
        lines.append(f"- Recommendation: {c.recommendation}")
        if f:
            lines.append(f"- Failed object: {f.failed_object or 'n/a'} | SAP message: {f.sap_message or 'n/a'} | "
                          f"Transport: {f.transport or 'n/a'} | Linked defect: {f.linked_defect or 'none'}")
        lines.append("")
    return "\n".join(lines)


async def run() -> None:
    print_header("Automation Report Analysis")
    try:
        facts = _build_failure_facts()
    except FileNotFoundError as exc:
        print_error(str(exc))
        return

    _print_trend()

    if not facts:
        print_info("No failures in the latest JUnit export - nothing to analyse.")
        return

    facts_by_id = {f.tcid: f for f in facts}

    with spinner("Analysing failures for probable cause (Gemini)..."):
        try:
            result = await report_analysis_agent.analyse_failures(_facts_to_plain_text(facts))
        except Exception as exc:  # noqa: BLE001
            print_error(f"LLM analysis failed: {exc}")
            return

    _print_classifications(result, facts_by_id)

    if confirm("Save this report to output/02_report_analysis.md?"):
        path = loader.write_report("02_report_analysis.md", _report_markdown(result, facts_by_id))
        console.print(f"[dim]Saved to {path}[/dim]")
