from agents.ado_actions_agent import list_projects
from agents.exploratory_agent import generate_exploratory_ideas


def _choose_from_list(items, label: str):
    for i, item in enumerate(items, start=1):
        print(f"  {i}. {item.name} (id: {item.id})")
    while True:
        choice = input(f"Select a {label} by number: ").strip()
        if choice.isdigit() and 1 <= int(choice) <= len(items):
            return items[int(choice) - 1]
        print("Invalid selection, try again.")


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

    feature = input("Feature (optional, press Enter to skip): ").strip()
    feature = feature or None

    print("\nGenerating exploratory charters... this may take a moment.")
    try:
        result = await generate_exploratory_ideas(project, feature)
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