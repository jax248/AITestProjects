"""
Automation Script Generation agent (menu option 2). Per the baseline
architecture principle, this Agent has NO MCP toolset - it never decides to
fetch anything from Azure DevOps itself. All test case content is fetched
first via direct calls in agents/ado_actions_agent.py, then handed to this
agent as plain text in the user prompt. This avoids the reliability issues
documented in the baseline context (non-deterministic fetches, generation
output contaminated by the model's own research process).
"""

from pydantic_ai import Agent

from agents.gemini_model import build_gemini_model
from agents.prompt_loader import load_prompt
from models.script_generation import GeneratedScript
from models.test_case import TestCaseDetails

_agent = Agent(
    build_gemini_model(),
    output_type=GeneratedScript,
    system_prompt=load_prompt("script_generation.md"),
)


def _format_test_case(test_case: TestCaseDetails) -> str:
    lines = [
        f"### Test Case {test_case.id}: {test_case.title}",
        f"description: {test_case.description or '(none)'}",
        "steps_raw:",
        test_case.steps_raw or "(none - infer a reasonable flow from the title/description)",
    ]
    return "\n".join(lines)


async def generate_script(test_cases: list[TestCaseDetails]) -> GeneratedScript:
    """Runs the generation agent once, over all selected test cases together,
    so it can produce one cohesive .spec.ts file with one test() per case."""
    formatted = "\n\n".join(_format_test_case(tc) for tc in test_cases)
    user_prompt = (
        f"Generate a Playwright + TypeScript test file covering the following "
        f"{len(test_cases)} Azure DevOps test case(s):\n\n{formatted}"
    )
    result = await _agent.run(user_prompt)
    return result.output
