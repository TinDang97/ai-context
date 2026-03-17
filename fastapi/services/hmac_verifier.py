"""Chatwoot HMAC-SHA256 webhook signature verification."""
import hashlib
import hmac
import os

from fastapi import Header, HTTPException, Request


async def verify_chatwoot_signature(
    request: Request,
    x_chatwoot_signature: str | None = Header(None),
    x_chatwoot_timestamp: str | None = Header(None),
) -> bytes:
    """FastAPI dependency that verifies Chatwoot HMAC-SHA256 webhook signatures.

    Chatwoot (>= v4.11) signs webhooks using:
        sha256=HMAC-SHA256(secret, "{timestamp}.{raw_body}")

    Older Chatwoot versions (< v4.6) do NOT send signature headers at all.
    When headers are absent and CHATWOOT_WEBHOOK_SECRET is set, the request
    is accepted without verification (backwards-compatible). If headers ARE
    present, HMAC must match.

    Args:
        request: The FastAPI Request object.
        x_chatwoot_signature: Value of the X-Chatwoot-Signature header (optional).
        x_chatwoot_timestamp: Value of the X-Chatwoot-Timestamp header (optional).

    Returns:
        Raw request body bytes on successful verification.

    Raises:
        HTTPException 401: If signature headers are present but invalid.
    """
    raw_body: bytes = await request.body()

    # If no signature headers sent (older Chatwoot), accept without verification
    if x_chatwoot_signature is None or x_chatwoot_timestamp is None:
        return raw_body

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
