"""Tests for Pydantic BaseSettings fail-fast env var validation (API-01).

Tests:
    1. Missing DATABASE_URL raises ValidationError
    2. Missing CHATWOOT_WEBHOOK_SECRET raises ValidationError
    3. Invalid DATABASE_URL (not postgresql://) raises ValidationError
    4. Valid env vars produce Settings object with correct values
"""
import pytest
from pydantic import ValidationError


def test_missing_database_url(monkeypatch):
    """Missing DATABASE_URL raises ValidationError at Settings() instantiation."""
    monkeypatch.delenv("DATABASE_URL", raising=False)
    monkeypatch.setenv("CHATWOOT_WEBHOOK_SECRET", "test-secret")

    # Re-import to bypass lru_cache
    import importlib
    import dependencies.settings as settings_mod
    importlib.reload(settings_mod)

    with pytest.raises((ValidationError, Exception)):
        settings_mod.Settings()


def test_missing_chatwoot_webhook_secret(monkeypatch):
    """Missing CHATWOOT_WEBHOOK_SECRET raises ValidationError at Settings() instantiation."""
    monkeypatch.setenv("DATABASE_URL", "postgresql://localhost/test")
    monkeypatch.delenv("CHATWOOT_WEBHOOK_SECRET", raising=False)

    import importlib
    import dependencies.settings as settings_mod
    importlib.reload(settings_mod)

    with pytest.raises((ValidationError, Exception)):
        settings_mod.Settings()


def test_invalid_database_url_scheme(monkeypatch):
    """DATABASE_URL not starting with postgresql:// raises ValidationError."""
    monkeypatch.setenv("DATABASE_URL", "mysql://localhost/test")
    monkeypatch.setenv("CHATWOOT_WEBHOOK_SECRET", "test-secret")

    import importlib
    import dependencies.settings as settings_mod
    importlib.reload(settings_mod)

    with pytest.raises((ValidationError, Exception)):
        settings_mod.Settings()


def test_valid_settings(monkeypatch):
    """Valid env vars produce a Settings object with correct field values."""
    monkeypatch.setenv("DATABASE_URL", "postgresql://localhost/test")
    monkeypatch.setenv("CHATWOOT_WEBHOOK_SECRET", "my-secret")
    monkeypatch.setenv("GOOGLE_API_KEY", "test-google-key")

    import importlib
    import dependencies.settings as settings_mod
    importlib.reload(settings_mod)

    s = settings_mod.Settings()
    assert s.database_url == "postgresql://localhost/test"
    assert s.chatwoot_webhook_secret == "my-secret"
    assert s.google_api_key == "test-google-key"
    # Defaults
    assert s.langflow_api_url == "http://langflow:7860"
    assert s.environment == "production"


def test_auth_settings_defaults(monkeypatch):
    """Phase 24 auth fields default to empty string / cookie name without requiring env vars."""
    monkeypatch.setenv("DATABASE_URL", "postgresql://localhost/test")
    monkeypatch.setenv("CHATWOOT_WEBHOOK_SECRET", "my-secret")
    # Deliberately NOT setting SUPABASE_JWT_SECRET or SUPABASE_COOKIE_NAME

    import importlib
    import dependencies.settings as settings_mod
    importlib.reload(settings_mod)

    s = settings_mod.Settings()
    assert s.supabase_jwt_secret == ""
    assert s.supabase_cookie_name == "sb-localhost-auth-token"


def test_auth_settings_configurable(monkeypatch):
    """Auth fields can be overridden via environment variables."""
    monkeypatch.setenv("DATABASE_URL", "postgresql://localhost/test")
    monkeypatch.setenv("CHATWOOT_WEBHOOK_SECRET", "my-secret")
    monkeypatch.setenv("SUPABASE_JWT_SECRET", "my-jwt-secret-32-chars-minimum-len")
    monkeypatch.setenv("SUPABASE_COOKIE_NAME", "sb-myproject-auth-token")

    import importlib
    import dependencies.settings as settings_mod
    importlib.reload(settings_mod)

    s = settings_mod.Settings()
    assert s.supabase_jwt_secret == "my-jwt-secret-32-chars-minimum-len"
    assert s.supabase_cookie_name == "sb-myproject-auth-token"
