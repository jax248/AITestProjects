import asyncio

from ado_mcp.ado_server import wait_for_ado_mcp_ready
from flows import exploratory_tests, generate_test_cases, generate_test_data
from ui.console_ui import console, print_menu, print_warning

MENU_OPTIONS = [
    ("1", "Generate Test Cases"),
    ("2", "Generate Test Data"),
    ("3", "Exploratory Test Charters"),
    ("4", "Exit"),
]


async def main() -> None:
    console.print("[bold cyan]Starting ADO Test Agent...[/bold cyan]\n")

    ado_ready = await wait_for_ado_mcp_ready()

    if not ado_ready:
        print_warning(
            "Could not confirm the Azure DevOps MCP server is ready after several "
            "attempts. Option 2 (Generate Test Data) doesn't need it and should still "
            "work - options 1 and 3 may fail or need another retry."
        )

    while True:
        print_menu("ADO Test Agent", MENU_OPTIONS)
        choice = console.input("[bold]Select an option (1-4): [/bold]").strip()

        if choice == "1":
            await generate_test_cases.run()
        elif choice == "2":
            await generate_test_data.run()
        elif choice == "3":
            await exploratory_tests.run()
        elif choice == "4":
            console.print("[bold cyan]Goodbye.[/bold cyan]")
            break
        else:
            print_warning("Invalid choice, please select 1-4.")


if __name__ == "__main__":
    asyncio.run(main())
