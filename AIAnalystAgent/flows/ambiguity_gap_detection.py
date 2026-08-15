"""
Flow 2 - Requirement Ambiguity & Gap Detection. Read-only, display-first: for
each selected user story, fetches its title/description/acceptance criteria
directly (no LLM in the fetch step) and hands that plain text to
ambiguity_agent, which has no ADO/MCP tool access of its own. Nothing is
written back to ADO.
"""

from agents import ado_actions_agent
from agents.ambiguity_agent import analyze_user_story
from models.ambiguity import AmbiguityReport
from ui.console_ui import (
    choose_from_list,
    choose_multiple_from_list,
    print_ambiguity_report,
    print_header,
    print_info,
    print_warning,
    spinner,
)


async def run() -> None:
    print_header("Requirement Ambiguity & Gap Detection")

    projects = await ado_actions_agent.list_projects()
    if not projects.projects:
        print_warning("No projects found.")
        return
    project = choose_from_list(projects.projects, "project")

    stories = await ado_actions_agent.list_user_stories(project.name)
    if not stories.stories:
        print_warning("No user stories found in this project.")
        return

    selected = choose_multiple_from_list(stories.stories, "user story")
    target_stories = selected if selected else stories.stories
    if not selected:
        print_info(f"No selection made - scanning all {len(target_stories)} user stories in the project.")

    report = AmbiguityReport()
    for story in target_stories:
        with spinner(f"Analyzing user story {story.id}: {story.name} ..."):
            details = await ado_actions_agent.get_work_item_details(project.name, story.id)
            findings = await analyze_user_story(
                story_id=details.id,
                title=details.title,
                description=details.description or "",
                acceptance_criteria=details.acceptance_criteria or "",
            )
        report.results.append(findings)

    print_ambiguity_report(report)