"""Central configuration read from environment variables (see .env.example)."""
from __future__ import annotations
import os
from dataclasses import dataclass


def _int(name: str, default: int) -> int:
    try:
        return int(os.getenv(name, default))
    except ValueError:
        return default


@dataclass(frozen=True)
class Settings:
    llm_provider: str = "mock"
    llm_timeout: int = 30
    max_repo_mb: int = 50
    max_zip_mb: int = 25
    max_file_kb: int = 512
    max_iterations: int = 8
    token_budget: int = 60000
    investigation_timeout: int = 300
    workspace_dir: str = "./data/workspaces"
    sandbox_image: str = "acii-sandbox:py"
    sandbox_timeout: int = 60
    sandbox_memory_mb: int = 256


def load_settings() -> Settings:
    return Settings(
        llm_provider=os.getenv("LLM_PROVIDER", "mock"),
        llm_timeout=_int("LLM_TIMEOUT_SECONDS", 30),
        max_repo_mb=_int("MAX_REPO_SIZE_MB", 50),
        max_zip_mb=_int("MAX_ZIP_SIZE_MB", 25),
        max_file_kb=_int("MAX_FILE_SIZE_KB", 512),
        max_iterations=_int("MAX_AGENT_ITERATIONS", 8),
        token_budget=_int("MAX_TOKEN_BUDGET", 60000),
        investigation_timeout=_int("INVESTIGATION_TIMEOUT_SECONDS", 300),
        workspace_dir=os.getenv("WORKSPACE_DIR", "./data/workspaces"),
        sandbox_image=os.getenv("SANDBOX_DOCKER_IMAGE", "acii-sandbox:py"),
        sandbox_timeout=_int("SANDBOX_TIMEOUT_SECONDS", 60),
        sandbox_memory_mb=_int("SANDBOX_MEMORY_MB", 256),
    )
