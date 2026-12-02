"""Environment and runtime configuration loader (zero external dependencies)."""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path


DEFAULT_MODELS: dict[str, str] = {
    "gemini": "gemini-2.5-flash",
    "openai": "gpt-4o-mini",
    "anthropic": "claude-3-5-sonnet-latest",
    "ollama": "llama3.1",
    "offline": "deterministic-template",
}


def load_dotenv(env_path: Path | None = None) -> dict[str, str]:
    """Parse a simple .env file into os.environ (without overwriting existing vars)."""
    loaded: dict[str, str] = {}
    candidate = env_path or (Path.cwd() / ".env")
    if not candidate.is_file():
        return loaded

    for raw_line in candidate.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, _, value = line.partition("=")
        key = key.strip()
        value = value.strip()
        if (value.startswith('"') and value.endswith('"')) or (
            value.startswith("'") and value.endswith("'")
        ):
            value = value[1:-1]
        if key and key not in os.environ:
            os.environ[key] = value
            loaded[key] = value
    return loaded


@dataclass(slots=True)
class AppConfig:
    """Resolved runtime configuration for AutoLabMatch."""

    openalex_email: str = ""
    semantic_scholar_api_key: str = ""
    llm_provider: str = "offline"
    llm_model: str = ""
    gemini_api_key: str = ""
    openai_api_key: str = ""
    anthropic_api_key: str = ""
    ollama_base_url: str = "http://localhost:11434"
    cache_dir: Path = Path(".autolabmatch_cache")
    max_per_institution_week: int = 2
    followup_days: int = 10

    @property
    def resolved_model(self) -> str:
        if self.llm_model:
            return self.llm_model
        return DEFAULT_MODELS.get(self.llm_provider.lower(), "deterministic-template")

    @classmethod
    def from_env(cls, env_path: Path | None = None) -> "AppConfig":
        load_dotenv(env_path)
        provider = os.environ.get("AUTOLABMATCH_LLM_PROVIDER", "").strip().lower()
        if not provider:
            # Auto-detect if user configured a single provider key
            if os.environ.get("GEMINI_API_KEY"):
                provider = "gemini"
            elif os.environ.get("OPENAI_API_KEY"):
                provider = "openai"
            elif os.environ.get("ANTHROPIC_API_KEY"):
                provider = "anthropic"
            else:
                provider = "offline"

        def _int_env(name: str, default: int) -> int:
            raw = os.environ.get(name, "").strip()
            try:
                return int(raw) if raw else default
            except ValueError:
                return default

        return cls(
            openalex_email=os.environ.get("OPENALEX_EMAIL", "").strip(),
            semantic_scholar_api_key=os.environ.get("SEMANTIC_SCHOLAR_API_KEY", "").strip(),
            llm_provider=provider,
            llm_model=os.environ.get("AUTOLABMATCH_LLM_MODEL", "").strip(),
            gemini_api_key=os.environ.get("GEMINI_API_KEY", "").strip(),
            openai_api_key=os.environ.get("OPENAI_API_KEY", "").strip(),
            anthropic_api_key=os.environ.get("ANTHROPIC_API_KEY", "").strip(),
            ollama_base_url=os.environ.get(
                "OLLAMA_BASE_URL", "http://localhost:11434"
            ).strip(),
            cache_dir=Path(
                os.environ.get("AUTOLABMATCH_CACHE_DIR", ".autolabmatch_cache")
            ),
            max_per_institution_week=_int_env("AUTOLABMATCH_MAX_PER_INSTITUTION_WEEK", 2),
            followup_days=_int_env("AUTOLABMATCH_FOLLOWUP_DAYS", 10),
        )
