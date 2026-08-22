from pathlib import Path

from rich import box
from rich.table import Table

import input_files
from agents.load_profile_agent import generate_load_profile
from config import settings
from ui.console_ui import confirm, console, print_error, print_header, print_info, print_success, print_warning, spinner

OUTPUT_DIR = Path(__file__).parent.parent / settings.app.output_dir
REQUIRED = ["nfr_sla", "baseline_results"]


def _render(result) -> None:
    console.print(f"\n[bold]{result.summary}[/bold]\n")

    table = Table(title="Recommended Load Profile", box=box.SIMPLE_HEAVY, header_style="bold blue")
    table.add_column("Transaction")
    table.add_column("Population")
    table.add_column("Arrival Rate")
    table.add_column("Think Time")
    table.add_column("Concurrent Users", justify="right")
    for p in result.populations:
        table.add_row(
            p.transaction_name, p.neoload_population, p.target_arrival_rate,
            p.think_time_seconds, str(p.concurrent_users),
        )
    console.print(table)

    if result.mismatches:
        mtable = Table(title="Profile Mismatches vs NFR/SLA", box=box.SIMPLE, header_style="bold yellow")
        mtable.add_column("Area")
        mtable.add_column("Issue")
        mtable.add_column("Recommendation")
        for m in result.mismatches:
            mtable.add_row(m.area, m.issue, m.recommendation)
        console.print(mtable)

    if result.notes:
        print_info(result.notes)


async def run() -> None:
    print_header("Load Profile Modelling")

    missing = input_files.check_missing(REQUIRED)
    if missing:
        print_error(f"Missing required input file(s): {', '.join(missing)}. Add them to input/ and try again.")
        return

    nfr_sla = input_files.load_nfr_sla()
    baseline_results = input_files.load_baseline_results()

    with spinner("Building load profile..."):
        result = await generate_load_profile(nfr_sla, baseline_results)

    _render(result)

    out_path = OUTPUT_DIR / "load_profile_recommendation.md"
    out_path.write_text(result.model_dump_json(indent=2))
    print_success(f"Saved to {out_path.relative_to(OUTPUT_DIR.parent)}")

    if confirm("\nRun Anomaly Detection now?"):
        peak_missing = input_files.check_missing(["peak_results"])
        if peak_missing:
            print_warning(
                "peak_results not found in input/ yet. Run your NeoLoad test using this "
                "load profile, drop the results file in input/ as 'peak_results.<ext>', "
                "then select Anomaly Detection from the main menu."
            )
            return
        from flows import anomaly_detection_flow  # local import avoids a circular import at module load

        await anomaly_detection_flow.run()