from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

from dotenv import load_dotenv

load_dotenv(Path(__file__).resolve().parents[1] / ".env")


@dataclass(frozen=True)
class Settings:
    memory_backend: str = os.getenv("MEMORY_BACKEND", "hindsight").lower()
    hindsight_base_url: str = os.getenv("HINDSIGHT_BASE_URL", "")
    hindsight_api_key: str = os.getenv("HINDSIGHT_API_KEY", "")
    hindsight_bank_id: str = os.getenv("HINDSIGHT_BANK_ID", "pr-guard-demo")
    groq_api_key: str = os.getenv("GROQ_API_KEY", "")
    groq_primary_model: str = os.getenv("GROQ_PRIMARY_MODEL", "openai/gpt-oss-120b")
    groq_fallback_model: str = os.getenv("GROQ_FALLBACK_MODEL", "qwen/qwen3-32b")


settings = Settings()
