from agents.ado_actions_agent import list_projects, list_user_stories
from agents.exploratory_agent import generate_exploratory_ideas


def _choose_from_list(items, label: str):
    for i, item in enumerate(items, start=1):
        print(f"  {i}. {item.name} (id: {item.id})")
    while True:
        choice = input(f"Select a {label} by number: ").strip()
        if choice.isdigit() and 1 <= int(choice) <= len(items):
            return items[int(choice) - 1]
        print("Invalid selection, try again.")


def _choose_multiple_from_list(items, label: str):
    """
    Multi-selection - pick one or more items via comma-separated numbers,
    e.g. "1,3,5". Enter with no input skips entirely (returns an empty list).
    """
    for i, item in enumerate(items, start=1):
        print(f"  {i}. {item.name} (id: {item.id})")
    print(f"Enter {label} numbers separated by commas (e.g. 1,3,5), or press Enter to use all of them.")
    while True:
        raw = input(f"Select {label}(s): ").strip()
        if not raw:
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

        seen = set()
        unique_indices = [i for i in indices if not (i in seen or seen.add(i))]
        return [items[i - 1] for i in unique_indices]


async def run() -> None:
    print("\n=== Exploratory Test Charters ===")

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
        return

    if not user_stories:
        print(f"No user stories found in project '{project}'.")
        return

    print("\nAvailable user stories:")
    selected = _choose_multiple_from_list(user_stories, "user story")

    scope = selected if selected else user_stories
    scope_ids = [s.id for s in scope]

    if selected:
        print(f"\n{len(scope)} user story/stories selected.")
    else:
        print(f"\nNo selection made - using all {len(scope)} user stories as context.")

    feature = input("Specific feature to explore (optional, press Enter to skip): ").strip()
    feature = feature or None

    print("\nGenerating exploratory charters... this may take a moment.")

    try:
        result = await generate_exploratory_ideas(project, scope_ids, feature)
    except Exception as exc:  # noqa: BLE001
        print(f"Failed to generate exploratory charters: {exc}")
        return

    if not result.charters:
        print("No charters were generated.")
        return

    for i, charter in enumerate(result.charters, start=1):
        print(f"\n--- Charter {i}: {charter.title} ---")
        if charter.area:
            print(f"Area: {charter.area}")
        print(f"Mission: {charter.mission}")
        print("Ideas:")
        for idea in charter.ideas:
            print(f"  - {idea}")

    print("\n(Display only - exploratory results are never saved to ADO.)")