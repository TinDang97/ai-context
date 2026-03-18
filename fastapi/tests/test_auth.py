"""Tests for fastapi/dependencies/auth.py — get_optional_user, get_optional_user_from_cookie, AuthenticatedUser.

Phase 24: additive auth. get_optional_user NEVER raises HTTPException.
All failures return None.
"""
import base64
import json
import time
from typing import Optional
from unittest.mock import MagicMock

import jwt
import pytest
from fastapi.security import HTTPAuthorizationCredentials

from dependencies.auth import (
    AuthenticatedUser,
    _decode_jwt,
    get_optional_user,
    get_optional_user_from_cookie,
)
from dependencies.settings import get_settings

TEST_SECRET = "test-jwt-secret-minimum-32-chars-xxxxxxxxxxxxxxxx"
TEST_AUDIENCE = "authenticated"
TEST_USER_ID = "user-uuid-1234"
TEST_EMAIL = "test@example.com"


def _make_jwt(
    *,
    secret: str = TEST_SECRET,
    user_id: str = TEST_USER_ID,
    email: str = TEST_EMAIL,
    audience: str = TEST_AUDIENCE,
    exp_offset: int = 3600,
    app_metadata: Optional[dict] = None,
) -> str:
    """Generate a test JWT with configurable parameters."""
    now = int(time.time())
    payload = {
        "sub": user_id,
        "email": email,
        "role": "authenticated",
        "aud": audience,
        "iat": now,
        "exp": now + exp_offset,
    }
    if app_metadata is not None:
        payload["app_metadata"] = app_metadata
    return jwt.encode(payload, secret, algorithm="HS256")


def _make_cookie_value(access_token: str, *, base64url_encode: bool = True) -> str:
    """Create a Supabase session cookie value."""
    data = json.dumps({"access_token": access_token, "refresh_token": "refresh-token-xyz"})
    if base64url_encode:
        encoded = base64.urlsafe_b64encode(data.encode()).decode().rstrip("=")
        return encoded
    return data


@pytest.fixture(autouse=True)
def patch_settings(monkeypatch):
    """Set required env vars and clear settings cache before each test."""
    monkeypatch.setenv("DATABASE_URL", "postgresql://localhost/test")
    monkeypatch.setenv("CHATWOOT_WEBHOOK_SECRET", "test-webhook-secret")
    monkeypatch.setenv("SUPABASE_JWT_SECRET", TEST_SECRET)
    monkeypatch.setenv("SUPABASE_COOKIE_NAME", "sb-test-auth-token")
    get_settings.cache_clear()
    yield
    get_settings.cache_clear()


# ---------------------------------------------------------------------------
# AuthenticatedUser
# ---------------------------------------------------------------------------

class TestAuthenticatedUser:
    def test_parses_basic_claims(self):
        payload = {
            "sub": TEST_USER_ID,
            "email": TEST_EMAIL,
            "role": "authenticated",
        }
        user = AuthenticatedUser(payload)
        assert user.user_id == TEST_USER_ID
        assert user.email == TEST_EMAIL
        assert user.role == "authenticated"

    def test_user_role_defaults_to_agent_when_app_metadata_missing(self):
        payload = {"sub": TEST_USER_ID}
        user = AuthenticatedUser(payload)
        assert user.user_role == "agent"

    def test_user_role_defaults_to_agent_when_user_role_key_absent(self):
        payload = {"sub": TEST_USER_ID, "app_metadata": {"org_id": "org-123"}}
        user = AuthenticatedUser(payload)
        assert user.user_role == "agent"

    def test_user_role_reads_from_app_metadata(self):
        payload = {
            "sub": TEST_USER_ID,
            "app_metadata": {"user_role": "admin", "org_id": "org-456"},
        }
        user = AuthenticatedUser(payload)
        assert user.user_role == "admin"
        assert user.org_id == "org-456"

    def test_org_id_is_none_when_absent(self):
        payload = {"sub": TEST_USER_ID}
        user = AuthenticatedUser(payload)
        assert user.org_id is None

    def test_email_is_none_when_absent(self):
        payload = {"sub": TEST_USER_ID}
        user = AuthenticatedUser(payload)
        assert user.email is None


# ---------------------------------------------------------------------------
# get_optional_user — Bearer token path
# ---------------------------------------------------------------------------

class TestGetOptionalUser:
    def test_optional_user_missing_returns_none(self):
        """No credentials → None, no exception."""
        result = get_optional_user(creds=None)
        assert result is None

    def test_optional_user_valid_returns_authenticated_user(self):
        """Valid JWT → AuthenticatedUser with correct fields."""
        token = _make_jwt()
        creds = MagicMock(spec=HTTPAuthorizationCredentials)
        creds.credentials = token

        result = get_optional_user(creds=creds)

        assert result is not None
        assert isinstance(result, AuthenticatedUser)
        assert result.user_id == TEST_USER_ID
        assert result.email == TEST_EMAIL

    def test_optional_user_expired_returns_none(self):
        """Expired JWT → None, not an exception."""
        token = _make_jwt(exp_offset=-3600)  # expired 1 hour ago
        creds = MagicMock(spec=HTTPAuthorizationCredentials)
        creds.credentials = token

        result = get_optional_user(creds=creds)
        assert result is None

    def test_optional_user_wrong_secret_returns_none(self):
        """JWT signed with wrong secret → None."""
        token = _make_jwt(secret="wrong-secret-that-is-not-the-real-one-xxxxx")
        creds = MagicMock(spec=HTTPAuthorizationCredentials)
        creds.credentials = token

        result = get_optional_user(creds=creds)
        assert result is None

    def test_optional_user_wrong_audience_returns_none(self):
        """JWT with wrong audience → None."""
        token = _make_jwt(audience="service_role")
        creds = MagicMock(spec=HTTPAuthorizationCredentials)
        creds.credentials = token

        result = get_optional_user(creds=creds)
        assert result is None

    def test_optional_user_malformed_token_returns_none(self):
        """Garbage token string → None, not an exception."""
        creds = MagicMock(spec=HTTPAuthorizationCredentials)
        creds.credentials = "this.is.not.a.jwt"

        result = get_optional_user(creds=creds)
        assert result is None

    def test_optional_user_never_raises_http_exception(self):
        """Critical Phase 24 contract: no HTTPException raised on any input."""
        from fastapi import HTTPException

        for bad_token in ["", "garbage", "a.b.c", _make_jwt(exp_offset=-1)]:
            creds = MagicMock(spec=HTTPAuthorizationCredentials)
            creds.credentials = bad_token
            try:
                result = get_optional_user(creds=creds)
                assert result is None
            except HTTPException:
                pytest.fail(f"HTTPException raised for token: {bad_token!r}")


# ---------------------------------------------------------------------------
# _decode_jwt — empty secret shortcircuit
# ---------------------------------------------------------------------------

class TestDecodeJwt:
    def test_returns_none_for_expired_token(self, monkeypatch):
        """Expired JWT → _decode_jwt returns None (Settings already enforces non-empty secret)."""
        token = _make_jwt(exp_offset=-3600)
        result = _decode_jwt(token)
        assert result is None

    def test_returns_authenticated_user_for_valid_token(self):
        """Valid JWT → _decode_jwt returns AuthenticatedUser."""
        token = _make_jwt()
        result = _decode_jwt(token)
        assert result is not None
        assert isinstance(result, AuthenticatedUser)
        assert result.user_id == TEST_USER_ID


# ---------------------------------------------------------------------------
# get_optional_user_from_cookie
# ---------------------------------------------------------------------------

class TestGetOptionalUserFromCookie:
    def _make_request(self, cookies: dict) -> MagicMock:
        """Create a mock FastAPI Request with specified cookies."""
        request = MagicMock()
        request.cookies = cookies
        return request

    def test_cookie_absent_returns_none(self):
        """No cookie in request → None."""
        request = self._make_request({})
        result = get_optional_user_from_cookie(request)
        assert result is None

    def test_cookie_extraction_valid_base64url(self):
        """Valid base64url-encoded cookie with access_token → AuthenticatedUser."""
        token = _make_jwt()
        cookie_value = _make_cookie_value(token, base64url_encode=True)
        request = self._make_request({"sb-test-auth-token": cookie_value})

        result = get_optional_user_from_cookie(request)

        assert result is not None
        assert isinstance(result, AuthenticatedUser)
        assert result.user_id == TEST_USER_ID

    def test_cookie_extraction_valid_plain_json(self):
        """Cookie with plain JSON (non-base64) fallback → AuthenticatedUser."""
        token = _make_jwt()
        cookie_value = _make_cookie_value(token, base64url_encode=False)
        request = self._make_request({"sb-test-auth-token": cookie_value})

        result = get_optional_user_from_cookie(request)

        assert result is not None
        assert result.user_id == TEST_USER_ID

    def test_cookie_invalid_json_returns_none(self):
        """Malformed cookie value → None, not an exception."""
        request = self._make_request({"sb-test-auth-token": "not-valid-json-or-base64!!!"})
        result = get_optional_user_from_cookie(request)
        assert result is None

    def test_cookie_missing_access_token_returns_none(self):
        """Cookie JSON with no access_token field → None."""
        data = json.dumps({"refresh_token": "some-refresh"})
        encoded = base64.urlsafe_b64encode(data.encode()).decode().rstrip("=")
        request = self._make_request({"sb-test-auth-token": encoded})

        result = get_optional_user_from_cookie(request)
        assert result is None

    def test_cookie_with_expired_token_returns_none(self):
        """Cookie contains expired JWT → None."""
        token = _make_jwt(exp_offset=-3600)
        cookie_value = _make_cookie_value(token, base64url_encode=True)
        request = self._make_request({"sb-test-auth-token": cookie_value})

        result = get_optional_user_from_cookie(request)
        assert result is None

    def test_cookie_name_from_settings(self, monkeypatch):
        """Cookie lookup uses SUPABASE_COOKIE_NAME setting."""
        monkeypatch.setenv("SUPABASE_COOKIE_NAME", "sb-custom-auth-token")
        get_settings.cache_clear()

        token = _make_jwt()
        cookie_value = _make_cookie_value(token)

        # Wrong name → None
        request_wrong = self._make_request({"sb-test-auth-token": cookie_value})
        assert get_optional_user_from_cookie(request_wrong) is None

        # Correct name → AuthenticatedUser
        request_correct = self._make_request({"sb-custom-auth-token": cookie_value})
        result = get_optional_user_from_cookie(request_correct)
        assert result is not None
        assert result.user_id == TEST_USER_ID
