"""Runtime configuration for VoiceLedger.

Every value has a safe default so the application starts with no .env file and
no API credentials. Provider keys are read only on the server.
"""
from __future__ import annotations

import os
from datetime import datetime
from zoneinfo import ZoneInfo

APP_NAME = "VoiceLedger"
API_PREFIX = "/api/v1"


def env(name: str, default: str = "") -> str:
    return os.getenv(name, default).strip()


def database_url() -> str:
    return env("DATABASE_URL", "sqlite:///./voiceledger.db")


def timezone() -> ZoneInfo:
    try:
        return ZoneInfo(env("APP_TIMEZONE", "Asia/Kolkata"))
    except Exception:
        return ZoneInfo("Asia/Kolkata")


def shop_now() -> datetime:
    """Naive local shop time. All business dates use Asia/Kolkata by default."""
    return datetime.now(timezone()).replace(tzinfo=None)


def today() -> str:
    return shop_now().date().isoformat()


def demo_mode() -> bool:
    return env("DEMO_MODE", "true").lower() in {"1", "true", "yes", "on"}


def seed_history() -> bool:
    return env("DEMO_SEED_HISTORY", "false").lower() in {"1", "true", "yes", "on"}


def groq_api_key() -> str:
    return env("GROQ_API_KEY")


def stt_model() -> str:
    return env("GROQ_STT_MODEL", env("GROQ_TRANSCRIPTION_MODEL", "whisper-large-v3-turbo"))


def llm_model() -> str:
    return env("GROQ_LLM_MODEL", env("GROQ_INTENT_MODEL", "openai/gpt-oss-20b"))


def stt_provider() -> str:
    return env("STT_PROVIDER", "groq").lower()


def cors_origins() -> list[str]:
    raw = env("CORS_ORIGINS", "*")
    if raw == "*":
        return ["*"]
    return [part.strip() for part in raw.split(",") if part.strip()]


def is_ai_configured() -> bool:
    return bool(groq_api_key())


def is_transcription_configured() -> bool:
    return bool(groq_api_key()) and stt_provider() == "groq"
