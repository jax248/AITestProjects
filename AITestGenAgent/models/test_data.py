"""
Test data flow doesn't use a fixed schema - the user defines fields/types at
runtime (single-line format, e.g. "name:string, age:int, is_active:bool").
This module parses that string and builds a matching Pydantic model on the fly,
which is then used as the agent's output_type so Gemini's output is validated
against the exact shape the user asked for.
"""

from datetime import date
from typing import Any, Dict, List, Tuple, Type

from pydantic import BaseModel, EmailStr, create_model

# Supported field types and the sample format shown to the user at the prompt
SUPPORTED_TYPES: Dict[str, Any] = {
    "string": str,
    "int": int,
    "float": float,
    "bool": bool,
    "date": date,
    "email": EmailStr,
}

SCHEMA_SAMPLE = (
    "Enter schema as: field1:type1, field2:type2, ...\n"
    f"Supported types: {', '.join(SUPPORTED_TYPES.keys())}\n"
    "Example: name:string, age:int, signup_date:date, is_active:bool"
)


def parse_schema(schema_str: str) -> List[Tuple[str, str]]:
    """Parse a single-line schema string into a list of (field_name, type_str) tuples."""
    fields: List[Tuple[str, str]] = []
    for part in schema_str.split(","):
        part = part.strip()
        if not part:
            continue
        if ":" not in part:
            raise ValueError(f"Invalid field definition: '{part}'. Expected format 'field:type'.")
        name, type_str = part.split(":", 1)
        name = name.strip()
        type_str = type_str.strip().lower()
        if not name:
            raise ValueError(f"Empty field name in definition: '{part}'.")
        if type_str not in SUPPORTED_TYPES:
            raise ValueError(
                f"Unsupported type '{type_str}' for field '{name}'. "
                f"Supported types: {', '.join(SUPPORTED_TYPES.keys())}"
            )
        fields.append((name, type_str))

    if not fields:
        raise ValueError("Schema must define at least one field.")

    return fields


def build_record_model(fields: List[Tuple[str, str]]) -> Type[BaseModel]:
    """Build a dynamic Pydantic model representing a single data record."""
    field_definitions: Dict[str, Any] = {
        name: (SUPPORTED_TYPES[type_str], ...) for name, type_str in fields
    }
    return create_model("DynamicTestDataRecord", **field_definitions)  # type: ignore[call-overload]


def build_records_list_model(record_model: Type[BaseModel]) -> Type[BaseModel]:
    """Wrap the record model in a list container - this is what gets passed as output_type."""
    return create_model(  # type: ignore[call-overload]
        "DynamicTestDataRecordList", records=(List[record_model], ...)
    )
