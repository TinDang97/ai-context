"""FastAPI security dependency for Langflow callback Bearer token verification.

Uses hmac.compare_digest for constant-time token comparison to prevent
timing side-channel attacks.
"""
import hmac
import os

from fastapi import HTTPException, Security
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

_bearer = HTTPBearer()


def verify_callback_token(
    credentials: HTTPAuthorizationCredentials = Security(_bearer),
) -> str:
    """Verify the Bearer token against LANGFLOW_CALLBACK_SECRET.

    Raises:
        HTTPException(500): LANGFLOW_CALLBACK_SECRET env var is not set.
        HTTPException(401): Token does not match the configured secret.

    Returns:
        The verified token string.
    """
    secret = os.environ.get("LANGFLOW_CALLBACK_SECRET", "")
    if not secret:
        raise HTTPException(status_code=500, detail="Callback secret not configured")
    if not hmac.compare_digest(credentials.credentials, secret):
        raise HTTPException(status_code=401, detail="Invalid callback token")
    return credentials.credentials
