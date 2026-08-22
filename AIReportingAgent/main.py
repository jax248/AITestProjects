import asyncio

from ado_mcp.ado_server import wait_for_ado_mcp_ready
from agents import ado_actions_agent
from flows import (
    ado_data_validation,
    defect_triage,
    report_analysis,
    sla_breach_monitoring,
    test_result_summary,
)
from ui.console_ui import choose_from_list, console, print_error, print_menu, print_warning

MENU_OPTIONS = [
    ("1", "AI Defect Triage & Cleanup"),
    ("2", "Report Analysis & Recommendation"),
    ("3", "Test-Result Summarisation"),
    ("4", "ADO Data Validation"),
    ("5", "Daily SLA-Breach Monitoring"),
    ("6", "Exit"),
]

# Flows that need a live ADO project. Report Analysis (2) is excluded - it
# only reads local Tosca execution files, no ADO project involved, so it
# never triggers the picker.
NEEDS_PROJECT = {"1", "3", "4", "5"}


async def pick_project():
    """Fetches the real project list from ADO and asks the user to choose one -
    called fresh after each menu selection that needs it, rather than once at
    startup, so picking a different project for different actions in the same
    session is just picking it again, not a separate 'switch' step. Returns
    None if the fetch fails or the org has no projects."""
    try:
        with console.status("[bold cyan]Fetching your Azure DevOps projects...[/bold cyan]", spinner="dots"):
            project_list = await ado_actions_agent.list_projects()
    except Exception as exc:  # noqa: BLE001
        print_error(f"Could not fetch the project list from Azure DevOps: {exc}")
        return None

    if not project_list.projects:
        print_error("No projects were returned for this organization/PAT.")
        return None

    return choose_from_list(project_list.projects, "project")


async def main() -> None:
    console.print("[bold cyan]Starting Argus - SAP Project QE Agent...[/bold cyan]\n")

    ado_ready = await wait_for_ado_mcp_ready()
    if not ado_ready:
        print_warning(
            "Could not confirm the Azure DevOps MCP server is ready after several "
            "attempts. Options 1, 3, 4 and 5 need a live ADO project, so they'll "
            "likely fail until connectivity is fixed - check your .env ADO_PAT and "
            "config.yaml ado.organization."
        )

    while True:
        print_menu("Argus - SAP Project QE Agent", MENU_OPTIONS)
        choice = console.input("[bold]Select an option (1-6): [/bold]").strip()

        project = None
        if choice in NEEDS_PROJECT:
            project = await pick_project()
            if project is None:
                print_warning("No project selected - returning to menu.")
                continue

        if choice == "1":
            await defect_triage.run(project.name)
        elif choice == "2":
            await report_analysis.run()
        elif choice == "3":
            await test_result_summary.run(project.name)
        elif choice == "4":
            await ado_data_validation.run(project.name)
        elif choice == "5":
            await sla_breach_monitoring.run(project.name)
        elif choice == "6":
            console.print("[bold cyan]Goodbye.[/bold cyan]")
            break
        else:
            print_warning("Invalid choice, please select 1-6.")


if __name__ == "__main__":
    asyncio.run(main())