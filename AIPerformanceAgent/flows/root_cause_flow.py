from pathlib import Path

from rich import box
from rich.panel import Panel
from rich.table import Table

import input_files
from agents.root_cause_agent import analyze_root_cause
from config import settings
from ui.console_ui import console, print_error, print_header, print_success, spinner

OUTPUT_DIR = Path(__file__).parent.parent / settings.app.output_dir
ANOMALIES_PATH = OUTPUT_DIR / "agent2_anomalies.json"
REQUIRED = ["infra_monitors", "architecture_diagram"]


def _render(result) -> None:
    console.print(f"\n[bold]{result.summary}[/bold]\n")

    table = Table(title="Probable Causes (for human confirmation)", box=box.SIMPLE_HEAVY, header_style="bold blue")
    table.add_column("Anomaly")
    table.add_column("Probable Cause")
    table.add_column("Tier")
    table.add_column("Confidence")
    for pc in result.probable_causes:
        table.add_row(pc.anomaly_reference, pc.probable_cause, pc.tier, pc.confidence)
    console.print(table)

    for pc in result.probable_causes:
        if pc.supporting_evidence:
            console.print(
                Panel(
                    "\n".join(f"• {e}" for e in pc.supporting_evidence),
                    title=f"Evidence: {pc.anomaly_reference}",
                    border_style="dim",
                    box=box.SIMPLE,
                )
            )

    console.print(f"\n[bold yellow]{result.confirmation_note}[/bold yellow]")
    if result.diagram_reference_notes:
        console.print(f"[dim]{result.diagram_reference_notes}[/dim]")


async def run() -> None:
    print_header("Root Cause Analysis")

    if not ANOMALIES_PATH.exists():
        print_error(
            "No flagged anomalies found (output/agent2_anomalies.json is missing). "
            "Run Anomaly Detection first."
        )
        return

    missing = input_files.check_missing(REQUIRED)
    if missing:
        print_error(f"Missing required input file(s): {', '.join(missing)}. Add them to input/ and try again.")
        return

    anomalies_json = ANOMALIES_PATH.read_text()
    infra_monitors = input_files.load_infra_monitors()
    diagram = input_files.load_architecture_diagram()

    with spinner("Correlating anomalies with infrastructure data..."):
        result = await analyze_root_cause(anomalies_json, infra_monitors, diagram)

    _render(result)

    out_path = OUTPUT_DIR / "root_cause_report.md"
    out_path.write_text(result.model_dump_json(indent=2))
    print_success(f"Saved to {out_path.relative_to(OUTPUT_DIR.parent)}")
