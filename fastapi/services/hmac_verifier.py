"""Chatwoot HMAC-SHA256 webhook signature verification."""
import hashlib
import hmac
import os

from fastapi import Header, HTTPException, Request


async def verify_chatwoot_signature(
    request: Request,
    x_chatwoot_signature: str = Header(...),
    x_chatwoot_timestamp: str = Header(...),
) -> bytes:
    """FastAPI dependency that verifies Chatwoot HMAC-SHA256 webhook signatures.

    Chatwoot signs webhooks using:
        sha256=HMAC-SHA256(secret, "{timestamp}.{raw_body}")

    Args:
        request: The FastAPI Request object.
        x_chatwoot_signature: Value of the X-Chatwoot-Signature header.
        x_chatwoot_timestamp: Value of the X-Chatwoot-Timestamp header.

    Returns:
        Raw request body bytes on successful verification.

    Raises:
        HTTPException 401: If the signature is missing, invalid, or the body is tampered.
    """
    # Read raw body BEFORE any JSON parsing — signature is computed over raw bytes
    raw_body: bytes = await request.body()

    secret = os.environ.get("CHATWOOT_WEBHOOK_SECRET", "")
    message = f"{x_chatwoot_timestamp}.{raw_body.decode()}"
    expected_digest = (
        "sha256="
        + hmac.new(
            secret.encode(),
            message.encode(),
            hashlib.sha256,
        ).hexdigest()
    )

    if not hmac.compare_digest(expected_digest, x_chatwoot_signature):
        raise HTTPException(status_code=401, detail="Invalid signature")

    return raw_body
