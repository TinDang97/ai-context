"""Auth dependencies for FastAPI.

Phase 24: get_optional_user — additive, non-enforcing.
Phase 25: get_current_user — mandatory enforcement.

Design: Every code path returns either AuthenticatedUser or None.
HTTPException is NEVER raised — this is the Phase 24 contract.
"""
import base64
import json
import logging
from typing import Optional

import jwt
from fastapi import Depends, Request
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from dependencies.settings import get_settings

logger = logging.getLogger(__name__)

# auto_error=False means FastAPI does not raise 403 when Authorization header is absent
bearer_scheme = HTTPBearer(auto_error=False)


class AuthenticatedUser:
    """Decoded JWT claims for an authenticated Supabase user."""

    def __init__(self, payload: dict) -> None:
        self.user_id: str = payload["sub"]
        self.email: Optional[str] = payload.get("email")
        self.role: str = payload.get("role", "authenticated")
        app_meta = payload.get("app_metadata", {})
        self.user_role: str = app_meta.get("user_role", "agent")
        self.org_id: Optional[str] = app_meta.get("org_id")


def _decode_jwt(token: str) -> Optional[AuthenticatedUser]:
    """Decode and validate a Supabase HS256 JWT. Returns None on any failure.

    Returns None immediately when supabase_jwt_secret is empty — ensures
    existing deployments without auth config continue working (Phase 24).
    """
    settings = get_settings()
    if not settings.supabase_jwt_secret:
        logger.debug("JWT decode skipped: supabase_jwt_secret not configured")
        return None
    try:
        payload = jwt.decode(
            token,
            settings.supabase_jwt_secret,
            algorithms=["HS256"],
            audience="authenticated",
        )
        return AuthenticatedUser(payload)
    except jwt.ExpiredSignatureError:
        logger.debug("JWT expired")
        return None
    except jwt.InvalidTokenError as e:
        logger.debug("JWT invalid: %s", e)
        return None


def get_optional_user(
    creds: Optional[HTTPAuthorizationCredentials] = Depends(bearer_scheme),
) -> Optional[AuthenticatedUser]:
    """Non-enforcing JWT dependency for Phase 24 additive auth.

    Returns AuthenticatedUser if Bearer token is present and valid.
    Returns None if token is absent or invalid.
    Never raises HTTPException — additive-only.

    Usage:
        @router.get("/api/v1/conversations")
        async def list_conversations(
            user: Optional[AuthenticatedUser] = Depends(get_optional_user),
        ):
            if user:
                logger.info("auth.user_id", user_id=user.user_id)
    """
    if creds is None:
        return None
    return _decode_jwt(creds.credentials)


def get_optional_user_from_cookie(
    request: Request,
) -> Optional[AuthenticatedUser]:
    """Extract user from Supabase session cookie (for SSE endpoint).

    Cookie name is configurable via SUPABASE_COOKIE_NAME setting
    (default: sb-localhost-auth-token).

    Cookie value: @supabase/ssr stores the session as base64url-encoded JSON
    with shape {"access_token": "...", "refresh_token": "..."}.
    Falls back to plain JSON parsing for development environments.

    Used by SSE stream endpoint because EventSource cannot send
    Authorization headers (W3C EventSource spec limitation).
    """
    settings = get_settings()
    raw = request.cookies.get(settings.supabase_cookie_name)
    if raw is None:
        return None
    try:
        try:
            # Primary: base64url-encoded JSON (production @supabase/ssr format)
            padded = raw + "=" * (-len(raw) % 4)
            data = json.loads(base64.urlsafe_b64decode(padded))
        except Exception:
            # Fallback: plain JSON (dev/testing environments)
            data = json.loads(raw)
        access_token = data.get("access_token")
        if not access_token:
            return None
        return _decode_jwt(access_token)
    except Exception:
        logger.debug("Cookie parse failed for cookie %r", settings.supabase_cookie_name)
        return None
