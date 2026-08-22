import asyncio

import input_files
from flows import anomaly_detection_flow, load_profile_flow, root_cause_flow
from ui.console_ui import console, print_menu, print_warning

MENU_OPTIONS = [
    ("1", "AI Workload / Load Profile Modelling"),
    ("2", "Anomaly Detection on Performance Metrics"),
    ("3", "AI Root Cause Analysis for Bottlenecks"),
    ("4", "Exit"),
]

ALL_ARTIFACTS = ["nfr_sla", "baseline_results", "peak_results", "infra_monitors", "architecture_diagram"]


def _print_input_status() -> None:
    missing = input_files.check_missing(ALL_ARTIFACTS)
    present = [a for a in ALL_ARTIFACTS if a not in missing]
    console.print(f"[dim]input/ - present: {', '.join(present) or 'none'}[/dim]")
    if missing:
        console.print(f"[dim]input/ - missing: {', '.join(missing)}[/dim]")


async def main() -> None:
    console.print("[bold cyan]Starting Performance Agent...[/bold cyan]\n")
    _print_input_status()

    while True:
        print_menu("Performance Agent", MENU_OPTIONS)
        choice = console.input("[bold]Select an option (1-4): [/bold]").strip()

        if choice == "1":
            await load_profile_flow.run()
        elif choice == "2":
            await anomaly_detection_flow.run()
        elif choice == "3":
            await root_cause_flow.run()
        elif choice == "4":
            console.print("[bold cyan]Goodbye.[/bold cyan]")
            break
        else:
            print_warning("Invalid choice, please select 1-4.")


if __name__ == "__main__":
    asyncio.run(main())
