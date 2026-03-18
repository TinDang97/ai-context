"""Auth dependencies for FastAPI.

Phase 24: get_optional_user — additive, non-enforcing.
         get_optional_user_from_cookie — additive, never raises.

Phase 25: get_required_user — mandatory JWT enforcement. Raises HTTPException(401).
          require_manager — role gate (manager/admin). Raises HTTPException(403).
          get_required_user_from_cookie — mandatory SSE cookie auth. Raises HTTPException(401).

Design: Phase 24 functions return AuthenticatedUser or None (no HTTPException raised).
        Phase 25 functions always return AuthenticatedUser or raise HTTPException.
        NEVER use get_optional_user on a protected endpoint after Phase 25.
"""
import base64
import json
import logging
from typing import Optional

import jwt
from fastapi import Depends, HTTPException, Request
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


# ---------------------------------------------------------------------------
# Phase 25: Mandatory enforcement dependencies
# ---------------------------------------------------------------------------


def get_required_user(
    creds: Optional[HTTPAuthorizationCredentials] = Depends(bearer_scheme),
) -> AuthenticatedUser:
    """Mandatory JWT enforcement for Phase 25.

    Raises HTTPException(401) when token is absent or invalid.
    NEVER returns None — callers always receive AuthenticatedUser.

    Usage:
        @router.get("/api/v1/conversations")
        async def list_conversations(
            user: AuthenticatedUser = Depends(get_required_user),
        ):
            ...
    """
    if creds is None:
        raise HTTPException(status_code=401, detail="MISSING_TOKEN")
    user = _decode_jwt(creds.credentials)
    if user is None:
        raise HTTPException(status_code=401, detail="INVALID_TOKEN")
    return user


def require_manager(
    user: AuthenticatedUser = Depends(get_required_user),
) -> AuthenticatedUser:
    """Require manager or admin role. Raises 403 for agent-role users.

    Usage:
        @router.get("/api/v1/analytics")
        async def get_analytics(
            user: AuthenticatedUser = Depends(require_manager),
        ):
            ...
    """
    if user.user_role not in ("manager", "admin"):
        raise HTTPException(status_code=403, detail="INSUFFICIENT_PERMISSIONS")
    return user


def get_required_user_from_cookie(
    request: Request,
) -> AuthenticatedUser:
    """Mandatory cookie auth for SSE endpoints (Phase 25).

    Raises HTTPException(401) when cookie is absent or token invalid.
    Cannot be used as Depends() for SSE — call inline before EventSourceResponse
    to ensure the HTTP error is raised before the SSE stream starts.

    Usage:
        @router.get("/{conversation_id}/stream")
        async def stream_assist(request: Request, ...) -> EventSourceResponse:
            user = get_required_user_from_cookie(request)  # raises 401 if invalid
            ...
            return EventSourceResponse(generator, ...)
    """
    user = get_optional_user_from_cookie(request)
    if user is None:
        raise HTTPException(status_code=401, detail="SSE_AUTH_REQUIRED")
    return user
