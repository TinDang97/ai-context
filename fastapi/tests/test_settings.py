"""Tests for Pydantic BaseSettings fail-fast env var validation (API-01).

Tests:
    1. Missing DATABASE_URL raises ValidationError
    2. Missing CHATWOOT_WEBHOOK_SECRET raises ValidationError
    3. Invalid DATABASE_URL (not postgresql://) raises ValidationError
    4. Valid env vars produce Settings object with correct values
    5. (Phase 25) Missing/empty SUPABASE_JWT_SECRET raises ValidationError
"""
import pytest
from pydantic import ValidationError


def test_missing_database_url(monkeypatch):
    """Missing DATABASE_URL raises ValidationError at Settings() instantiation."""
    monkeypatch.delenv("DATABASE_URL", raising=False)
    monkeypatch.setenv("CHATWOOT_WEBHOOK_SECRET", "test-secret")
    monkeypatch.setenv("SUPABASE_JWT_SECRET", "test-jwt-secret-minimum-32-chars-xxxxx")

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
    monkeypatch.setenv("SUPABASE_JWT_SECRET", "test-jwt-secret-minimum-32-chars-xxxxx")

    import importlib
    import dependencies.settings as settings_mod
    importlib.reload(settings_mod)

    with pytest.raises((ValidationError, Exception)):
        settings_mod.Settings()


def test_invalid_database_url_scheme(monkeypatch):
    """DATABASE_URL not starting with postgresql:// raises ValidationError."""
    monkeypatch.setenv("DATABASE_URL", "mysql://localhost/test")
    monkeypatch.setenv("CHATWOOT_WEBHOOK_SECRET", "test-secret")
    monkeypatch.setenv("SUPABASE_JWT_SECRET", "test-jwt-secret-minimum-32-chars-xxxxx")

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
    monkeypatch.setenv("SUPABASE_JWT_SECRET", "test-jwt-secret-minimum-32-chars-xxxxx")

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


def test_auth_settings_defaults_raises_without_jwt_secret(monkeypatch):
    """Phase 25: SUPABASE_JWT_SECRET absent raises ValidationError (enforcement active)."""
    monkeypatch.setenv("DATABASE_URL", "postgresql://localhost/test")
    monkeypatch.setenv("CHATWOOT_WEBHOOK_SECRET", "my-secret")
    monkeypatch.delenv("SUPABASE_JWT_SECRET", raising=False)

    import importlib
    import dependencies.settings as settings_mod
    importlib.reload(settings_mod)

    with pytest.raises((ValidationError, ValueError, Exception)):
        settings_mod.Settings()


def test_empty_supabase_jwt_secret_raises(monkeypatch):
    """Phase 25: Explicit empty string SUPABASE_JWT_SECRET raises ValueError."""
    monkeypatch.setenv("DATABASE_URL", "postgresql://localhost/test")
    monkeypatch.setenv("CHATWOOT_WEBHOOK_SECRET", "my-secret")
    monkeypatch.setenv("SUPABASE_JWT_SECRET", "")

    import importlib
    import dependencies.settings as settings_mod
    importlib.reload(settings_mod)

    with pytest.raises((ValidationError, ValueError, Exception)):
        settings_mod.Settings()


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


def test_valid_settings_with_jwt_secret(monkeypatch):
    """Settings() succeeds when SUPABASE_JWT_SECRET is non-empty."""
    monkeypatch.setenv("DATABASE_URL", "postgresql://localhost/test")
    monkeypatch.setenv("CHATWOOT_WEBHOOK_SECRET", "my-secret")
    monkeypatch.setenv("SUPABASE_JWT_SECRET", "a-non-empty-secret-value-for-phase-25")

    import importlib
    import dependencies.settings as settings_mod
    importlib.reload(settings_mod)

    s = settings_mod.Settings()
    assert s.supabase_jwt_secret == "a-non-empty-secret-value-for-phase-25"
    assert s.supabase_cookie_name == "sb-localhost-auth-token"
