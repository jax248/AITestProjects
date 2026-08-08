import asyncio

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
