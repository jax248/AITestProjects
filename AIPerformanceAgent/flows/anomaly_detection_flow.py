from pathlib import Path

from rich import box
from rich.table import Table

import input_files
from agents.anomaly_detection_agent import detect_anomalies
from config import settings
from ui.console_ui import confirm, console, print_error, print_header, print_success, print_warning, spinner

OUTPUT_DIR = Path(__file__).parent.parent / settings.app.output_dir
REQUIRED = ["nfr_sla", "baseline_results", "peak_results"]
ANOMALIES_PATH = OUTPUT_DIR / "agent2_anomalies.json"


def _render(result) -> None:
    console.print(f"\n[bold]{result.summary}[/bold]\n")

    vtable = Table(title="Pass/Fail by Transaction", box=box.SIMPLE_HEAVY, header_style="bold blue")
    vtable.add_column("Transaction")
    vtable.add_column("Result")
    vtable.add_column("p90 (ms)", justify="right")
    vtable.add_column("SLA Target (ms)", justify="right")
    vtable.add_column("Error Rate %", justify="right")
    for v in result.verdicts:
        status = "[green]PASS[/green]" if v.passed else "[bold red]FAIL[/bold red]"
        vtable.add_row(
            v.transaction_name, status,
            str(v.p90_response_time_ms) if v.p90_response_time_ms is not None else "-",
            str(v.sla_target_ms) if v.sla_target_ms is not None else "-",
            str(v.error_rate_pct) if v.error_rate_pct is not None else "-",
        )
    console.print(vtable)

    if result.anomalies:
        atable = Table(title="Flagged Anomalies", box=box.SIMPLE, header_style="bold yellow")
        atable.add_column("Transaction")
        atable.add_column("Metric")
        atable.add_column("When")
        atable.add_column("Magnitude")
        atable.add_column("Description")
        for a in result.anomalies:
            atable.add_row(a.transaction_name, a.metric, a.timestamp, a.breach_magnitude, a.description)
        console.print(atable)


async def run() -> None:
    print_header("Anomaly Detection")

    missing = input_files.check_missing(REQUIRED)
    if missing:
        print_error(f"Missing required input file(s): {', '.join(missing)}. Add them to input/ and try again.")
        return

    nfr_sla = input_files.load_nfr_sla()
    baseline_results = input_files.load_baseline_results()
    peak_results = input_files.load_peak_results()

    with spinner("Detecting anomalies..."):
        result = await detect_anomalies(nfr_sla, baseline_results, peak_results)

    _render(result)

    ANOMALIES_PATH.write_text(result.model_dump_json(indent=2))
    print_success(f"Saved to {ANOMALIES_PATH.relative_to(OUTPUT_DIR.parent)}")

    if not result.anomalies:
        console.print("[dim]No anomalies flagged - nothing for Root Cause Analysis to explain.[/dim]")
        return

    if confirm("\nRun Root Cause Analysis now?"):
        rc_missing = input_files.check_missing(["infra_monitors", "architecture_diagram"])
        if rc_missing:
            print_warning(f"Missing required input file(s) for Root Cause Analysis: {', '.join(rc_missing)}.")
            return
        from flows import root_cause_flow  # local import avoids a circular import at module load

        await root_cause_flow.run()