"""
Flash Navigator — Application Settings
=======================================
Centralized configuration loaded from environment variables / .env file.
Uses Pydantic Settings for validation and type coercion.
"""

from __future__ import annotations

from functools import lru_cache
from typing import Optional

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """All configuration for the Flash Navigator backend.

    Values are read from environment variables (case-insensitive) and from
    a .env file if present in the working directory.
    """

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",  # silently ignore unknown env vars
    )

    # ── Google GenAI (Gemini 2.5 Flash) ──────────────────────────────────
    google_api_key: str = ""
    gemini_model: str = "gemini-2.5-flash"

    # ── Google Cloud Platform ────────────────────────────────────────────
    gcp_project_id: str = ""
    gcp_location: str = "us-central1"

    # ── Firestore ────────────────────────────────────────────────────────
    firestore_database: str = "(default)"

    # ── Backend Server ───────────────────────────────────────────────────
    backend_port: int = 8080
    log_level: str = "INFO"

    # ── Browser / Playwright ─────────────────────────────────────────────
    browser_headless: bool = True
    browser_viewport_width: int = 1280
    browser_viewport_height: int = 720

    # ── Session Management ───────────────────────────────────────────────
    max_sessions: int = 10  # max concurrent browser sessions per instance
    session_timeout_seconds: int = 600  # 10 minutes idle timeout

    # ── Agent ────────────────────────────────────────────────────────────
    agent_max_steps: int = 20  # max actions per command before auto-stop
    agent_retry_attempts: int = 3

    # ── Audio ────────────────────────────────────────────────────────────
    stt_language_code: str = "en-US"
    tts_voice_name: str = "en-US-Neural2-J"
    tts_speaking_rate: float = 1.1

    # ── Optional overrides ───────────────────────────────────────────────
    cors_origins: str = "*"  # comma-separated origins, or * for dev


@lru_cache()
def get_settings() -> Settings:
    """Singleton accessor — cached after first call."""
    return Settings()
