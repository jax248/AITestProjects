import asyncio

from ado_mcp.ado_server import wait_for_ado_mcp_ready
from flows import ambiguity_gap_detection, risk_prioritization, traceability_coverage

MENU = """
==============================
 ADO Analyst Agent
==============================
1. Recommend UAT Scenarios
2. Requirement Ambiguity & Gap Detection
3. Risk-Based Prioritization Assistant
4. Traceability & Coverage Analysis
5. Regression Optimization
6. Exit
"""


async def main() -> None:
    print("Starting ADO Analyst Agent...\n")

    ado_ready = await wait_for_ado_mcp_ready()
    if not ado_ready:
        print(
            "\nCould not confirm the Azure DevOps MCP server is ready after several "
            "attempts. Every implemented flow in this tool reads from ADO, so options "
            "2-4 will likely fail until connectivity is confirmed - the menu will still "
            "show either way in case it recovers.\n"
        )

    while True:
        print(MENU)
        choice = input("Select an option (1-6): ").strip()

        if choice == "1":
            print("\nNot Implemented Yet\n")
        elif choice == "2":
            await ambiguity_gap_detection.run()
        elif choice == "3":
            await risk_prioritization.run()
        elif choice == "4":
            await traceability_coverage.run()
        elif choice == "5":
            print("\nNot Implemented Yet\n")
        elif choice == "6":
            print("Goodbye.")
            break
        else:
            print("Invalid choice, please select 1-6.")


if __name__ == "__main__":
    asyncio.run(main())
