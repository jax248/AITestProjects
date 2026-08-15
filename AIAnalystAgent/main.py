import asyncio

from ado_mcp.ado_server import wait_for_ado_mcp_ready
from flows import ambiguity_gap_detection, risk_prioritization, traceability_coverage
from ui.console_ui import ask, print_menu, print_success, print_warning

MENU_OPTIONS = [
    ("1", "Recommend UAT Scenarios"),
    ("2", "Requirement Ambiguity & Gap Detection"),
    ("3", "Risk-Based Prioritization Assistant"),
    ("4", "Traceability & Coverage Analysis"),
    ("5", "Regression Optimization"),
    ("6", "Exit"),
]


async def main() -> None:
    print_success("Starting ADO Analyst Agent...")

    ado_ready = await wait_for_ado_mcp_ready()
    if not ado_ready:
        print_warning(
            "Could not confirm the Azure DevOps MCP server is ready after several "
            "attempts. Every implemented flow in this tool reads from ADO, so options "
            "2-4 will likely fail until connectivity is confirmed - the menu will still "
            "show either way in case it recovers."
        )

    while True:
        print_menu("ADO Analyst Agent", MENU_OPTIONS)
        choice = ask("Select an option (1-6)")

        if choice == "1":
            print_warning("Not Implemented Yet")
        elif choice == "2":
            await ambiguity_gap_detection.run()
        elif choice == "3":
            await risk_prioritization.run()
        elif choice == "4":
            await traceability_coverage.run()
        elif choice == "5":
            print_warning("Not Implemented Yet")
        elif choice == "6":
            print_success("Goodbye.")
            break
        else:
            print_warning("Invalid choice, please select 1-6.")


if __name__ == "__main__":
    asyncio.run(main())