"""
Application configuration using Pydantic Settings.

Environment variables are loaded from .env file.
"""

from functools import lru_cache
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Application settings loaded from environment variables."""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=True,
    )

    # Database
    DATABASE_URL: str = "postgresql://user:password@localhost:5432/event_insights"

    # LLM Configuration
    LLM_API_KEY: str = ""
    LLM_MODEL: str = "gpt-4o-mini"
    LLM_TIMEOUT: int = 30
    LLM_MAX_RETRIES: int = 3

    # Security
    API_KEY_PREFIX: str = "test_"
    RATE_LIMIT_WINDOW_SECONDS: int = 3600  # 1 hour

    # Application
    DEBUG: bool = False
    LOG_LEVEL: str = "INFO"


# =============================================================================
# TEST API KEY (For Development & Evaluation)
# =============================================================================
# This key is pre-seeded on startup for zero-friction testing.
# Use this in Swagger UI, Postman, or curl - no setup required!
#
# ⚠️  In production, generate unique keys and disable auto-seeding.
# =============================================================================
TEST_API_KEY = "test_0123456789abcdef0123456789abcdef"
TEST_API_KEY_NAME = "Test Key (Auto-Generated)"


@lru_cache
def get_settings() -> Settings:
    """Get cached settings instance."""
    return Settings()
