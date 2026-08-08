"""
No ADO/MCP involved in this flow - test data generation is Gemini + Pydantic
validation only, per the original spec (Flow 2 never touches ADO).

VERIFY: `Agent` constructor kwargs against the pydantic-ai version you install.
"""

from typing import List, Tuple, Type

from pydantic import BaseModel
from pydantic_ai import Agent

from agents.gemini_model import build_gemini_model
from agents.prompt_loader import load_prompt

_SYSTEM_PROMPT = load_prompt("generate_test_data.md")


async def generate_test_data(
    fields: List[Tuple[str, str]],
    record_count: int,
    records_list_model: Type[BaseModel],
) -> BaseModel:
    agent = Agent(
        build_gemini_model(),
        system_prompt=_SYSTEM_PROMPT,
        output_type=records_list_model,
    )

    schema_description = ", ".join(f"{name}:{type_str}" for name, type_str in fields)
    user_prompt = (
        f"Schema: {schema_description}\n"
        f"Number of records to generate: {record_count}"
    )

    result = await agent.run(user_prompt)
    return result.output