from agents.ado_actions_agent import (
    create_and_attach_test_case,
    list_projects,
    list_test_plans,
    list_test_suites,
    list_user_stories,
)
from agents.test_case_agent import generate_test_cases, modify_test_cases


def _print_test_case(index: int, tc) -> None:
    print(f"\n--- Test Case {index} ---")
    print(f"Title: {tc.title}")
    print(f"Objective: {tc.objective}")
    if tc.preconditions:
        print(f"Preconditions: {tc.preconditions}")
    if tc.priority:
        print(f"Priority: {tc.priority}")
    print("Steps:")
    for i, step in enumerate(tc.steps, start=1):
        print(f"  {i}. Action: {step.action}")
        print(f"     Expected: {step.expected_result}")


def _choose_from_list(items, label: str, allow_skip: bool = False):
    """Single selection - pick exactly one item by number."""
    for i, item in enumerate(items, start=1):
        print(f"  {i}. {item.name} (id: {item.id})")
    skip_note = " (or 0 to skip)" if allow_skip else ""
    while True:
        choice = input(f"Select a {label} by number{skip_note}: ").strip()
        if allow_skip and choice == "0":
            return None
        if choice.isdigit() and 1 <= int(choice) <= len(items):
            return items[int(choice) - 1]
        print("Invalid selection, try again.")


def _choose_multiple_from_list(items, label: str, require_at_least_one: bool = False):
    """
    Multi-selection - pick one or more items via comma-separated numbers,
    e.g. "1,3,5". If require_at_least_one is False, Enter with no input skips
    entirely (returns an empty list). If True, empty input re-prompts instead
    of being accepted.
    """
    for i, item in enumerate(items, start=1):
        print(f"  {i}. {item.name} (id: {item.id})")

    if require_at_least_one:
        print(f"Enter {label} numbers separated by commas (e.g. 1,3,5). At least one is required.")
    else:
        print(f"Enter {label} numbers separated by commas (e.g. 1,3,5), or press Enter to skip.")

    while True:
        raw = input(f"Select {label}(s): ").strip()
        if not raw:
            if require_at_least_one:
                print(f"At least one {label} is required - please enter a number.")
                continue
            return []

        parts = [p.strip() for p in raw.split(",") if p.strip()]
        indices: list[int] = []
        valid = True
        for p in parts:
            if not p.isdigit() or not (1 <= int(p) <= len(items)):
                print(f"'{p}' is not a valid number in range 1-{len(items)}. Try again.")
                valid = False
                break
            indices.append(int(p))

        if not valid:
            continue

        # Dedupe while preserving first-seen order
        seen = set()
        unique_indices = [i for i in indices if not (i in seen or seen.add(i))]
        return [items[i - 1] for i in unique_indices]


async def run() -> None:
    print("\n=== Generate Test Cases ===")

    print("\nFetching projects...")
    try:
        projects = (await list_projects()).projects
    except Exception as exc:  # noqa: BLE001
        print(f"Failed to fetch projects: {exc}")
        return

    if not projects:
        print("No projects found in this organization.")
        return

    print("\nAvailable projects:")
    project_choice = _choose_from_list(projects, "project")
    project = project_choice.name

    print("\nFetching user stories for this project...")
    try:
        user_stories = (await list_user_stories(project)).stories
    except Exception as exc:  # noqa: BLE001
        print(f"Failed to fetch user stories: {exc}")
        print("Cannot proceed without user stories - terminating this flow.")
        return

    if not user_stories:
        print(
            f"No user stories found in project '{project}'. "
            "Cannot proceed without at least one - Please try again."
        )
        return

    print("\nAvailable user stories:")
    selected_stories = _choose_multiple_from_list(user_stories, "user story", require_at_least_one=True)

    reference_id = input("Reference test case ID (optional, press Enter to skip): ").strip()
    reference_id = reference_id or None

    all_test_cases = []

    for story in selected_stories:
        print(f"\nGenerating test case(s) for user story '{story.name}'... this may take a moment.")
        try:
            result = await generate_test_cases(project, story.id, reference_id)
        except Exception as exc:  # noqa: BLE001
            print(f"Failed to generate test cases for '{story.name}': {exc}")
            continue

        if not result.test_cases:
            print(f"No test cases were generated for '{story.name}'.")
            continue

        print(f"\n=== Test cases for user story: {story.name} (id: {story.id}) ===")
        for i, tc in enumerate(result.test_cases, start=1):
            _print_test_case(i, tc)
        all_test_cases.extend(result.test_cases)

    if not all_test_cases:
        print("\nNo test cases were generated overall.")
        return

    # Modification loop - keep applying changes until the user is satisfied
    while True:
        modify = input(
            "\nWould you like to modify anything in these test cases? (y/n): "
        ).strip().lower()
        if modify != "y":
            break

        instructions = input(
            "Describe what you'd like changed (e.g. 'add a negative test case for "
            "invalid input on test case 2', 'raise the priority of the login test'): "
        ).strip()
        if not instructions:
            print("No modification described - nothing changed.")
            continue

        print("\nApplying modification... this may take a moment.")
        try:
            modified_result = await modify_test_cases(all_test_cases, instructions)
        except Exception as exc:  # noqa: BLE001
            print(f"Failed to apply modification: {exc}")
            continue

        all_test_cases = list(modified_result.test_cases)

        print("\n=== Updated Test Cases ===")
        for i, tc in enumerate(all_test_cases, start=1):
            _print_test_case(i, tc)

    push = input(f"\nPush all {len(all_test_cases)} generated test case(s) to ADO? (y/n): ").strip().lower()
    if push != "y":
        print("Discarded - not pushed to ADO.")
        return

    print("\nFetching test plans...")
    try:
        plans = (await list_test_plans(project)).plans
    except Exception as exc:  # noqa: BLE001
        print(f"Failed to fetch test plans: {exc}")
        return

    if not plans:
        print("No test plans found for this project - cannot push.")
        return

    print("\nAvailable test plans:")
    plan = _choose_from_list(plans, "test plan")

    print("\nFetching test suites for the selected plan...")
    try:
        suites = (await list_test_suites(project, plan.id)).suites
    except Exception as exc:  # noqa: BLE001
        print(f"Failed to fetch test suites: {exc}")
        return

    if not suites:
        print("No test suites found in this plan - cannot push.")
        return

    print("\nAvailable test suites:")
    suite = _choose_from_list(suites, "test suite")

    for tc in all_test_cases:
        print(f"\nPushing '{tc.title}' to plan '{plan.name}' / suite '{suite.name}'...")
        try:
            status = await create_and_attach_test_case(project, plan.id, suite.id, tc)
            print(status)
        except Exception as exc:  # noqa: BLE001
            print(f"Failed to push test case '{tc.title}': {exc}")