"""
Loads config.yaml (non-secret settings) and .env (secrets) into a single
validated Settings object. Nothing else in the app should read os.environ
or config.yaml directly - import `settings` from here instead.
"""

import os
from pathlib import Path
from typing import List

import yaml
from dotenv import load_dotenv
from pydantic import BaseModel, Field, field_validator

load_dotenv()

CONFIG_PATH = Path(__file__).parent / "config.yaml"


class GeminiConfig(BaseModel):
    model: str
    temperature: float = 0.4
    api_key: str = Field(default_factory=lambda: os.getenv("GEMINI_API_KEY", ""))

    @field_validator("api_key")
    @classmethod
    def check_api_key(cls, v: str) -> str:
        if not v:
            raise ValueError(
                "GEMINI_API_KEY is not set. Copy .env.example to .env and add your key."
            )
        return v


class AdoConfig(BaseModel):
    organization: str
    # No `project` field here on purpose - it's not hardcoded anywhere.
    # main.py fetches the live project list via ado_actions_agent.list_projects()
    # at startup and has the user pick one; every flow receives that choice
    # as a parameter instead of reading a config default.
    #
    # No custom-field settings here either. SAP Transaction/SAP Message/
    # Transport ID/Automation Status/Tosca Test Case ID are all encoded as
    # "prefix:value" tokens in the standard System.Tags field instead of real
    # custom fields - see TAG_PREFIXES in agents/ado_actions_agent.py. This
    # avoids any ADO process customisation (no Inherited process needed) at
    # the cost of those 5 values not being natively queryable/filterable in
    # ADO's own UI the way a typed field would be.
    domains: List[str] = Field(default_factory=lambda: ["core", "test-plans"])
    pat: str = Field(default_factory=lambda: os.getenv("ADO_PAT", ""))

    @field_validator("organization")
    @classmethod
    def check_org(cls, v: str) -> str:
        if not v or v == "your-org-name":
            raise ValueError(
                "Set ado.organization in config.yaml to your real Azure DevOps org name."
            )
        return v

    @field_validator("pat")
    @classmethod
    def check_pat(cls, v: str) -> str:
        if not v:
            raise ValueError(
                "ADO_PAT is not set. Add it to .env - see README for how to create a PAT "
                "in Azure DevOps (needed because interactive OAuth doesn't support "
                "personal Microsoft accounts)."
            )
        return v


class McpConfig(BaseModel):
    command: str = "npx"
    args: List[str] = Field(default_factory=lambda: ["-y", "@azure-devops/mcp"])


class AppConfig(BaseModel):
    output_dir: str = "output"
    external_data_dir: str = "external_data/input"
    staleness_business_days: int = 5
    status_change_window_days: int = 30
    consecutive_passes_for_r5: int = 2


class Settings(BaseModel):
    gemini: GeminiConfig
    ado: AdoConfig
    mcp: McpConfig
    app: AppConfig


def load_settings() -> Settings:
    with open(CONFIG_PATH, "r") as f:
        raw = yaml.safe_load(f)
    raw.setdefault("gemini", {})
    return Settings(**raw)


settings = load_settings()