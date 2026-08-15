from agents.ado_actions_agent import (
    create_and_attach_test_case,
    list_projects,
    list_test_plans,
    list_test_suites,
    list_user_stories,
)
from agents.test_case_agent import generate_test_cases, modify_test_cases
from ui.console_ui import (
    ask,
    choose_from_list,
    choose_multiple_from_list,
    confirm,
    print_error,
    print_header,
    print_info,
    print_success,
    print_test_case,
    print_warning,
    spinner,
)


async def _generate_modify_and_push_cycle(project: str) -> bool:
    """One full cycle: pick user stories in `project`, generate, optionally
    modify, optionally push. Returns True if the caller should go on to ask
    whether to run another cycle (normal completion, including failures along
    the way), or False if the user explicitly chose to go back to the main
    menu at the user story selection step - in which case the caller should
    skip that follow-up question and return immediately."""

    with spinner("Fetching user stories for this project..."):
        try:
            user_stories = (await list_user_stories(project)).stories
        except Exception as exc:  # noqa: BLE001
            print_error(f"Failed to fetch user stories: {exc}")
            print_warning("Cannot proceed without user stories - terminating this flow.")
            return True

    if not user_stories:
        print_warning(
            f"No user stories found in project '{project}'. "
            "Cannot proceed without at least one - terminating this flow."
        )
        return True

    selected_stories = choose_multiple_from_list(
        user_stories, "user story", require_at_least_one=True, allow_back=True
    )

    if selected_stories is None:
        print_info("Returning to main menu.")
        return False

    reference_id = ask("Reference test case ID (optional, press Enter to skip)") or None

    all_test_cases = []

    for story in selected_stories:
        with spinner(f"Generating test case(s) for user story '{story.name}'..."):
            try:
                result = await generate_test_cases(project, story.id, reference_id)
            except Exception as exc:  # noqa: BLE001
                print_error(f"Failed to generate test cases for '{story.name}': {exc}")
                continue

        if not result.test_cases:
            print_warning(f"No test cases were generated for '{story.name}'.")
            continue

        print_info(f"Test cases for user story: {story.name} (id: {story.id})")
        for i, tc in enumerate(result.test_cases, start=1):
            print_test_case(i, tc)
        all_test_cases.extend(result.test_cases)

    if not all_test_cases:
        print_warning("No test cases were generated overall.")
        return True

    # Modification loop - keep applying changes until the user is satisfied
    while confirm("Would you like to modify anything in these test cases? (y/n)"):
        instructions = ask(
            "Describe what you'd like changed (e.g. 'add a negative test case for "
            "invalid input on test case 2', 'raise the priority of the login test')"
        )
        if not instructions:
            print_warning("No modification described - nothing changed.")
            continue

        with spinner("Applying modification..."):
            try:
                modified_result = await modify_test_cases(all_test_cases, instructions)
            except Exception as exc:  # noqa: BLE001
                print_error(f"Failed to apply modification: {exc}")
                continue

        all_test_cases = list(modified_result.test_cases)

        print_info("Updated Test Cases")
        for i, tc in enumerate(all_test_cases, start=1):
            print_test_case(i, tc)

    if not confirm(f"Push all {len(all_test_cases)} generated test case(s) to ADO? (y/n)"):
        print_warning("Discarded - not pushed to ADO.")
        return True

    with spinner("Fetching test plans..."):
        try:
            plans = (await list_test_plans(project)).plans
        except Exception as exc:  # noqa: BLE001
            print_error(f"Failed to fetch test plans: {exc}")
            return True

    if not plans:
        print_warning("No test plans found for this project - cannot push.")
        return True

    plan = choose_from_list(plans, "test plan")

    with spinner("Fetching test suites for the selected plan..."):
        try:
            suites = (await list_test_suites(project, plan.id)).suites
        except Exception as exc:  # noqa: BLE001
            print_error(f"Failed to fetch test suites: {exc}")
            return True

    if not suites:
        print_warning("No test suites found in this plan - cannot push.")
        return True

    suite = choose_from_list(suites, "test suite")

    for tc in all_test_cases:
        with spinner(f"Pushing '{tc.title}' to plan '{plan.name}' / suite '{suite.name}'..."):
            try:
                status = await create_and_attach_test_case(project, plan.id, suite.id, tc)
            except Exception as exc:  # noqa: BLE001
                print_error(f"Failed to push test case '{tc.title}': {exc}")
                continue
        print_success(status)

    return True


async def run() -> None:
    print_header("Generate Test Cases")

    with spinner("Fetching projects..."):
        try:
            projects = (await list_projects()).projects
        except Exception as exc:  # noqa: BLE001
            print_error(f"Failed to fetch projects: {exc}")
            return

    if not projects:
        print_warning("No projects found in this organization.")
        return

    project_choice = choose_from_list(projects, "project")
    project = project_choice.name

    while True:
        should_ask_to_continue = await _generate_modify_and_push_cycle(project)

        if not should_ask_to_continue:
            return

        if not confirm(f"Generate test cases for other user stories in '{project}'? (y/n)"):
            break