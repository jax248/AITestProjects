import asyncio

from ado_mcp.ado_server import wait_for_ado_mcp_ready
from flows import exploratory_tests, generate_test_cases, generate_test_data

MENU = """
==============================
 ADO Test Agent
==============================
1. Generate Test Cases
2. Generate Test Data
3. Exploratory Test Charters
4. Exit
"""


async def main() -> None:
    print("Starting ADO Test Agent...\n")

    ado_ready = await wait_for_ado_mcp_ready()
    if not ado_ready:
        print(
            "\nCould not confirm the Azure DevOps MCP server is ready after several "
            "attempts. Option 2 (Generate Test Data) doesn't need it and should still "
            "work - options 1 and 3 may fail or need another retry.\n"
        )

    while True:
        print(MENU)
        choice = input("Select an option (1-4): ").strip()

        if choice == "1":
            await generate_test_cases.run()
        elif choice == "2":
            await generate_test_data.run()
        elif choice == "3":
            await exploratory_tests.run()
        elif choice == "4":
            print("Goodbye.")
            break
        else:
            print("Invalid choice, please select 1-4.")


if __name__ == "__main__":
    asyncio.run(main())