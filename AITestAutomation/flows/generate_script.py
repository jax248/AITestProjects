"""
Menu option 2 - Automation Script Generation (Tosca).

Read-only against Azure DevOps: connects, lists projects, lists Test Case
work items in the chosen project, lets the user multi-select test cases,
fetches each one's full content directly (no LLM/tool access involved in the
fetch), then makes a single LLM call to generate one Playwright/TypeScript
file covering all selected test cases. Nothing is executed or written back
to ADO - output is shown in the CLI with an option to save it as a .ts file.
"""

from pathlib import Path

from agents.ado_actions_agent import get_test_case_details, list_projects, list_test_cases
from agents.script_generation_agent import generate_script
from config import settings
from flows.ui_helpers import choose_from_list, choose_multiple_from_list


async def run() -> None:
    print("\n--- Automation Script Generation ---\n")

    print("Fetching Azure DevOps projects...")
    try:
        projects = (await list_projects()).projects
    except Exception as exc:  # noqa: BLE001
        print(f"Could not fetch projects: {exc}")
        return

    if not projects:
        print("No projects found in this Azure DevOps organization.")
        return

    project = choose_from_list(projects, "project")

    print(f"\nFetching Test Case work items in '{project.name}'...")
    try:
        test_cases = (await list_test_cases(project.name)).test_cases
    except Exception as exc:  # noqa: BLE001
        print(f"Could not fetch test cases: {exc}")
        return

    if not test_cases:
        print(f"No Test Case work items found in '{project.name}'.")
        return

    selected = choose_multiple_from_list(
        test_cases, "test case", require_at_least_one=True
    )

    print(f"\nFetching details for {len(selected)} selected test case(s)...")
    details = []
    for tc in selected:
        try:
            details.append(await get_test_case_details(project.name, tc.id))
        except Exception as exc:  # noqa: BLE001
            print(f"  Skipping test case {tc.id} ({tc.name}) - could not fetch details: {exc}")

    if not details:
        print("Could not fetch details for any selected test case.")
        return

    print("\nGenerating Playwright/TypeScript script (this calls Gemini once)...")
    try:
        result = await generate_script(details)
    except Exception as exc:  # noqa: BLE001
        print(f"Script generation failed: {exc}")
        return

    print("\n" + "=" * 70)
    print(f"Suggested filename: {result.suggested_filename}")
    print("=" * 70)
    print(result.script)
    print("=" * 70 + "\n")

    save = input("Save this script as a .ts file? (y/n): ").strip().lower()
    if save != "y":
        print("Not saved.")
        return

    output_dir = Path(settings.app.output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)

    filename = result.suggested_filename.strip() or "generated-tests.spec.ts"
    if not filename.endswith(".ts"):
        filename += ".ts"

    out_path = output_dir / filename
    out_path.write_text(result.script)
    print(f"Saved to {out_path.resolve()}")
