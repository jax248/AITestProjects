import asyncio

from ado_mcp.ado_server import wait_for_ado_mcp_ready
from flows import generate_script, not_implemented
from ui.console_ui import ask, console, print_header, print_menu, print_warning

MENU_OPTIONS = [
    "Self Healing Locators - Tosca",
    "Automation Script Generation - Tosca",
    "Visual (Image Based) Validations",
    "NLP Test Case to Script Assistance - CoPilot",
    "Flaky Test Detection and Quarantine",
    "Exit",
]

OPTION_NAMES = {
    "1": "Self Healing Locators - Tosca",
    "3": "Visual (Image Based) Validations",
    "4": "NLP Test Case to Script Assistance - CoPilot",
    "5": "Flaky Test Detection and Quarantine",
}


async def main() -> None:
    print_header("Starting AITestAutomation")

    ado_ready = await wait_for_ado_mcp_ready()
    if not ado_ready:
        print_warning(
            "Could not confirm the Azure DevOps MCP server is ready after several "
            "attempts. Option 2 (Automation Script Generation) needs it and may fail "
            "or need another retry - the other options don't use it."
        )

    while True:
        print_menu("AITestAutomation", MENU_OPTIONS)
        choice = ask("Select an option (1-6)")

        if choice == "2":
            await generate_script.run()
        elif choice in OPTION_NAMES:
            await not_implemented.run(OPTION_NAMES[choice])
        elif choice == "6":
            console.print("Goodbye.")
            break
        else:
            print_warning("Invalid choice, please select 1-6.")


if __name__ == "__main__":
    asyncio.run(main())