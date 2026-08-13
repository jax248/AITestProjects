"""Output model for the Automation Script Generation flow's LLM step."""

from pydantic import BaseModel, Field


class GeneratedScript(BaseModel):
    suggested_filename: str = Field(
        description=(
            "A short, descriptive kebab-case or snake_case filename ending in "
            "'.spec.ts', e.g. 'login-and-checkout.spec.ts'. Should reflect what "
            "the test cases in this file cover, not be generic like 'test.ts'."
        )
    )
    script: str = Field(
        description=(
            "The complete, valid Playwright + TypeScript test file content, "
            "including imports. Nothing else - no markdown code fences, no "
            "commentary outside the file content."
        )
    )
