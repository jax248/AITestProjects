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
