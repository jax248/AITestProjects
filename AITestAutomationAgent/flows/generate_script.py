"""
Menu option 2 - Automation Script Generation (Tosca).

Read-only against Azure DevOps: connects, lists projects, lists Test Case
work items in the chosen project, lets the user multi-select test cases,
fetches each one's full content directly (no LLM/tool access involved in the
fetch), then makes a single LLM call to generate one Playwright/TypeScript
file covering all selected test cases. Nothing is executed or written back
to ADO - output is shown in the CLI with an option to save it as a .ts file.

After each generated script, the user is asked whether to generate another
one for more test cases - if so, the same (already-fetched) test case list
for the chosen project is shown again for a fresh selection, without
re-fetching the project or test case list from Azure DevOps. At the test
case selection prompt itself, entering 0 returns straight to the main menu.
"""

from pathlib import Path

from agents.ado_actions_agent import get_test_case_details, list_projects, list_test_cases
from agents.script_generation_agent import generate_script
from config import settings
from ui.console_ui import (
    choose_from_list,
    choose_multiple_from_list,
    confirm,
    print_error,
    print_generated_script,
    print_header,
    print_info,
    print_success,
    print_warning,
    spinner,
)


async def run() -> None:
    print_header("Automation Script Generation")

    with spinner("Fetching Azure DevOps projects..."):
        try:
            projects = (await list_projects()).projects
        except Exception as exc:  # noqa: BLE001
            print_error(f"Could not fetch projects: {exc}")
            return

    if not projects:
        print_warning("No projects found in this Azure DevOps organization.")
        return

    project = choose_from_list(projects, "project")

    with spinner(f"Fetching Test Case work items in '{project.name}'..."):
        try:
            test_cases = (await list_test_cases(project.name)).test_cases
        except Exception as exc:  # noqa: BLE001
            print_error(f"Could not fetch test cases: {exc}")
            return

    if not test_cases:
        print_warning(f"No Test Case work items found in '{project.name}'.")
        return

    # Test case list is fetched once per project above; each pass through
    # this loop just re-shows that same list for a fresh selection, so
    # generating for another batch doesn't re-hit ADO for the listing again.
    while True:
        went_back = await _select_and_generate(project.name, test_cases)
        if went_back:
            return

        if not confirm("Generate a script for more test cases?"):
            break


async def _select_and_generate(project_name: str, test_cases) -> bool:
    """One pass: select test cases from the already-fetched list, fetch their
    details, generate a script, display it, and optionally save it.

    Returns True if the user chose to go back to the main menu instead of
    selecting test cases (so run() should stop looping without asking
    "generate more?"), False otherwise."""
    selected = choose_multiple_from_list(
        test_cases, "test case", require_at_least_one=True, allow_back=True
    )
    if selected is None:
        print_info("Returning to the main menu.")
        return True

    details = []
    with spinner(f"Fetching details for {len(selected)} selected test case(s)..."):
        for tc in selected:
            try:
                details.append(await get_test_case_details(project_name, tc.id))
            except Exception as exc:  # noqa: BLE001
                print_warning(f"Skipping test case {tc.id} ({tc.name}) - could not fetch: {exc}")

    if not details:
        print_error("Could not fetch details for any selected test case.")
        return False

    with spinner("Generating Playwright/TypeScript script (this calls Gemini once)..."):
        try:
            result = await generate_script(details)
        except Exception as exc:  # noqa: BLE001
            print_error(f"Script generation failed: {exc}")
            return False

    print_generated_script(result.suggested_filename, result.script)

    if not confirm("Save this script as a .ts file?"):
        print_info("Not saved.")
        return False

    output_dir = Path(settings.app.output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)

    filename = result.suggested_filename.strip() or "generated-tests.spec.ts"
    if not filename.endswith(".ts"):
        filename += ".ts"

    out_path = output_dir / filename
    out_path.write_text(result.script)
    print_success(f"Saved to {out_path.resolve()}")
    return False