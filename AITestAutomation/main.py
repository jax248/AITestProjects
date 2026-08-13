import asyncio

from ado_mcp.ado_server import wait_for_ado_mcp_ready
from flows import generate_script, not_implemented

MENU = """
==================================================
 AITestAutomation
==================================================
1. Self Healing Locators - Tosca
2. Automation Script Generation - Tosca
3. Visual (Image Based) Validations
4. NLP Test Case to Script Assistance - CoPilot
5. Flaky Test Detection and Quarantine
6. Exit
"""

OPTION_NAMES = {
    "1": "Self Healing Locators - Tosca",
    "3": "Visual (Image Based) Validations",
    "4": "NLP Test Case to Script Assistance - CoPilot",
    "5": "Flaky Test Detection and Quarantine",
}


async def main() -> None:
    print("Starting AITestAutomation...\n")

    ado_ready = await wait_for_ado_mcp_ready()
    if not ado_ready:
        print(
            "\nCould not confirm the Azure DevOps MCP server is ready after several "
            "attempts. Option 2 (Automation Script Generation) needs it and may fail "
            "or need another retry - the other options don't use it.\n"
        )

    while True:
        print(MENU)
        choice = input("Select an option (1-6): ").strip()

        if choice == "2":
            await generate_script.run()
        elif choice in OPTION_NAMES:
            await not_implemented.run(OPTION_NAMES[choice])
        elif choice == "6":
            print("Goodbye.")
            break
        else:
            print("Invalid choice, please select 1-6.")


if __name__ == "__main__":
    asyncio.run(main())
