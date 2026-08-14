from agents.ado_actions_agent import list_projects, list_user_stories
from agents.exploratory_agent import generate_exploratory_ideas
from ui.console_ui import (
    ask,
    choose_from_list,
    choose_multiple_from_list,
    print_charter,
    print_error,
    print_header,
    print_info,
    print_warning,
    spinner,
)


async def run() -> None:
    print_header("Exploratory Test Charters")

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

    with spinner("Fetching user stories for this project..."):
        try:
            user_stories = (await list_user_stories(project)).stories
        except Exception as exc:  # noqa: BLE001
            print_error(f"Failed to fetch user stories: {exc}")
            return

    if not user_stories:
        print_warning(f"No user stories found in project '{project}'.")
        return

    selected = choose_multiple_from_list(user_stories, "user story")

    scope = selected if selected else user_stories
    scope_ids = [s.id for s in scope]

    if selected:
        print_info(f"{len(scope)} user story/stories selected.")
    else:
        print_info(f"No selection made - using all {len(scope)} user stories as context.")

    feature = ask("Specific feature to explore (optional, press Enter to skip)") or None

    with spinner("Generating exploratory charters..."):
        try:
            result = await generate_exploratory_ideas(project, scope_ids, feature)
        except Exception as exc:  # noqa: BLE001
            print_error(f"Failed to generate exploratory charters: {exc}")
            return

    if not result.charters:
        print_warning("No charters were generated.")
        return

    for i, charter in enumerate(result.charters, start=1):
        print_charter(i, charter)

    print_info("Display only - exploratory results are never saved to ADO.")
