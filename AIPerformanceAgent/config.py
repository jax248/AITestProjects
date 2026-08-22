"""
Loads config.yaml (non-secret settings) and .env (secrets) into a single
validated Settings object. Nothing else in the app should read os.environ
or config.yaml directly - import `settings` from here instead.

Unlike the ADO Test Agent baseline, this app has no MCP/ADO layer - all
inputs are files dropped into input/, so there's no AdoConfig/McpConfig here.
"""

import os
from pathlib import Path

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


class InputFilesConfig(BaseModel):
    """Expected filenames (stem only - see input_files.py for extension
    resolution) inside input_dir. Fixed names by design: the whole point of
    the input-folder convention is that the user always knows exactly what
    to name each artifact, regardless of which agent(s) they're about to run."""

    nfr_sla: str = "nfr_sla"
    baseline_results: str = "baseline_results"
    peak_results: str = "peak_results"
    infra_monitors: str = "infra_monitors"
    architecture_diagram: str = "architecture_diagram"


class AppConfig(BaseModel):
    input_dir: str = "input"
    output_dir: str = "output"
    files: InputFilesConfig = Field(default_factory=InputFilesConfig)


class Settings(BaseModel):
    gemini: GeminiConfig
    app: AppConfig = Field(default_factory=AppConfig)


def load_settings() -> Settings:
    with open(CONFIG_PATH, "r") as f:
        raw = yaml.safe_load(f)
    raw.setdefault("gemini", {})
    return Settings(**raw)


settings = load_settings()
