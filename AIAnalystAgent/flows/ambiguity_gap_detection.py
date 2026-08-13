"""
Flow 2 - Requirement Ambiguity & Gap Detection. Read-only, display-first: for
each selected user story, fetches its title/description/acceptance criteria
directly (no LLM in the fetch step) and hands that plain text to
ambiguity_agent, which has no ADO/MCP tool access of its own. Nothing is
written back to ADO.
"""

from agents import ado_actions_agent
from agents.ambiguity_agent import analyze_user_story
from flows.ui_helpers import choose_from_list, choose_multiple_from_list
from models.ambiguity import AmbiguityReport


async def run() -> None:
    print("\n--- Requirement Ambiguity & Gap Detection ---\n")

    projects = await ado_actions_agent.list_projects()
    if not projects.projects:
        print("No projects found.")
        return
    project = choose_from_list(projects.projects, "project")

    stories = await ado_actions_agent.list_user_stories(project.name)
    if not stories.stories:
        print("No user stories found in this project.")
        return

    selected = choose_multiple_from_list(stories.stories, "user story")
    target_stories = selected if selected else stories.stories
    if not selected:
        print(f"\nNo selection made - scanning all {len(target_stories)} user stories in the project.\n")

    report = AmbiguityReport()
    for story in target_stories:
        print(f"Analyzing user story {story.id}: {story.name} ...")
        details = await ado_actions_agent.get_work_item_details(project.name, story.id)
        findings = await analyze_user_story(
            story_id=details.id,
            title=details.title,
            description=details.description or "",
            acceptance_criteria=details.acceptance_criteria or "",
        )
        report.results.append(findings)

    _display(report)


def _display(report: AmbiguityReport) -> None:
    print("\n=== Ambiguity & Gap Findings ===\n")
    if not any(r.findings for r in report.results):
        print("No findings - all reviewed user stories look clear and complete.")
        return

    for result in report.results:
        print(f"User Story {result.user_story_id}: {result.user_story_title}")
        if not result.findings:
            print("  (no findings)")
        for f in result.findings:
            print(f"  - [{f.category.value}] {f.description}")
            print(f'      quoted: "{f.quoted_source_text}"')
        print()
