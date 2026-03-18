"""Pydantic BaseSettings for fail-fast env var validation (API-01).

Application refuses to start if required env vars are missing or invalid.
Reads from environment + .env file automatically.

Phase 25: SUPABASE_JWT_SECRET is now mandatory (fail-fast enforcement).
"""
from functools import lru_cache

from pydantic import model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8")

    # Required — no defaults — raises ValidationError if missing
    database_url: str
    chatwoot_webhook_secret: str
    google_api_key: str = ""  # Optional: empty string OK for dev/test

    # Optional with defaults
    langflow_api_url: str = "http://langflow:7860"
    langflow_api_key: str = ""
    ollama_extraction_url: str = ""
    ollama_extraction_model: str = "phi4-mini:3.8b"
    environment: str = "production"
    cors_origins: str = "http://localhost:3000"

    # Auth — Phase 25 (mandatory: supabase_jwt_secret must be non-empty)
    supabase_jwt_secret: str = ""
    supabase_cookie_name: str = "sb-localhost-auth-token"

    @model_validator(mode="after")
    def validate_auth_config(self) -> "Settings":
        if not self.database_url.startswith(("postgresql://", "postgresql+asyncpg://")):
            raise ValueError(
                "DATABASE_URL must start with postgresql:// or postgresql+asyncpg://"
            )
        if not self.supabase_jwt_secret:
            raise ValueError(
                "SUPABASE_JWT_SECRET must be set. "
                "Set SUPABASE_JWT_SECRET to the same value as GOTRUE_JWT_SECRET."
            )
        return self


@lru_cache
def get_settings() -> Settings:
    """Return cached Settings instance. Raises ValidationError if env vars invalid."""
    return Settings()
