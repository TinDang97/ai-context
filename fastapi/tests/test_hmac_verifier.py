"""Tests for Chatwoot HMAC-SHA256 webhook signature verification."""
import hashlib
import hmac
import os

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from services.hmac_verifier import verify_chatwoot_signature


def _make_test_app() -> FastAPI:
    """Minimal test app that uses the dependency directly."""
    test_app = FastAPI()

    @test_app.post("/webhook")
    async def webhook(body: bytes = None, raw_body=None):
        return {"ok": True}

    return test_app


def _compute_signature(secret: str, timestamp: str, raw_body: bytes) -> str:
    """Compute the expected Chatwoot HMAC-SHA256 signature."""
    message = f"{timestamp}.{raw_body.decode()}"
    digest = hmac.new(secret.encode(), message.encode(), hashlib.sha256).hexdigest()
    return f"sha256={digest}"


WEBHOOK_SECRET = "test_webhook_secret_12345"
TEST_TIMESTAMP = "1700000000"
TEST_BODY = b'{"event": "message_created", "id": 42}'


@pytest.fixture(autouse=True)
def set_webhook_secret(monkeypatch):
    monkeypatch.setenv("CHATWOOT_WEBHOOK_SECRET", WEBHOOK_SECRET)


class TestValidSignature:
    """Valid HMAC signatures must pass through and return raw body."""

    @pytest.mark.asyncio
    async def test_valid_signature_passes(self):
        """Correct signature must not raise and returns raw body bytes."""
        from unittest.mock import AsyncMock, MagicMock

        signature = _compute_signature(WEBHOOK_SECRET, TEST_TIMESTAMP, TEST_BODY)

        request = MagicMock()
        request.body = AsyncMock(return_value=TEST_BODY)

        result = await verify_chatwoot_signature(
            request=request,
            x_chatwoot_signature=signature,
            x_chatwoot_timestamp=TEST_TIMESTAMP,
        )
        assert result == TEST_BODY

    @pytest.mark.asyncio
    async def test_valid_signature_returns_raw_bytes(self):
        """Return value must be the original raw body bytes."""
        from unittest.mock import AsyncMock, MagicMock

        signature = _compute_signature(WEBHOOK_SECRET, TEST_TIMESTAMP, TEST_BODY)
        request = MagicMock()
        request.body = AsyncMock(return_value=TEST_BODY)

        result = await verify_chatwoot_signature(
            request=request,
            x_chatwoot_signature=signature,
            x_chatwoot_timestamp=TEST_TIMESTAMP,
        )
        assert isinstance(result, bytes)
        assert result == TEST_BODY


class TestInvalidSignature:
    """Invalid signatures must raise HTTPException 401."""

    @pytest.mark.asyncio
    async def test_invalid_signature_raises_401(self):
        """Wrong signature must raise HTTPException with status 401."""
        from unittest.mock import AsyncMock, MagicMock
        from fastapi import HTTPException

        request = MagicMock()
        request.body = AsyncMock(return_value=TEST_BODY)

        with pytest.raises(HTTPException) as exc_info:
            await verify_chatwoot_signature(
                request=request,
                x_chatwoot_signature="sha256=deadbeefdeadbeef",
                x_chatwoot_timestamp=TEST_TIMESTAMP,
            )
        assert exc_info.value.status_code == 401

    @pytest.mark.asyncio
    async def test_tampered_body_fails(self):
        """HMAC for original body must not match when body is tampered."""
        from unittest.mock import AsyncMock, MagicMock
        from fastapi import HTTPException

        original_body = b'{"event": "message_created", "id": 1}'
        tampered_body = b'{"event": "message_created", "id": 99}'

        # Signature computed over original body but request sends tampered body
        signature = _compute_signature(WEBHOOK_SECRET, TEST_TIMESTAMP, original_body)

        request = MagicMock()
        request.body = AsyncMock(return_value=tampered_body)

        with pytest.raises(HTTPException) as exc_info:
            await verify_chatwoot_signature(
                request=request,
                x_chatwoot_signature=signature,
                x_chatwoot_timestamp=TEST_TIMESTAMP,
            )
        assert exc_info.value.status_code == 401

    @pytest.mark.asyncio
    async def test_wrong_secret_fails(self):
        """Signature computed with wrong secret must raise 401."""
        from unittest.mock import AsyncMock, MagicMock
        from fastapi import HTTPException

        wrong_secret_signature = _compute_signature(
            "wrong_secret", TEST_TIMESTAMP, TEST_BODY
        )
        request = MagicMock()
        request.body = AsyncMock(return_value=TEST_BODY)

        with pytest.raises(HTTPException) as exc_info:
            await verify_chatwoot_signature(
                request=request,
                x_chatwoot_signature=wrong_secret_signature,
                x_chatwoot_timestamp=TEST_TIMESTAMP,
            )
        assert exc_info.value.status_code == 401


class TestTimingSafety:
    """Signature comparison must use hmac.compare_digest, not ==."""

    def test_uses_compare_digest(self):
        """Source code must use hmac.compare_digest for timing-safe comparison."""
        import inspect
        from services import hmac_verifier

        source = inspect.getsource(hmac_verifier)
        assert "compare_digest" in source, (
            "Must use hmac.compare_digest for timing-safe comparison"
        )


class TestNoSignatureHeaders:
    """Backwards compatibility: requests without signature headers must be accepted."""

    @pytest.mark.asyncio
    async def test_no_headers_accepted_without_verification(self):
        """verify_chatwoot_signature with both headers None returns raw body (no HTTPException)."""
        from unittest.mock import AsyncMock, MagicMock

        request = MagicMock()
        request.body = AsyncMock(return_value=TEST_BODY)

        # Both headers are None (older Chatwoot without signature support)
        result = await verify_chatwoot_signature(
            request=request,
            x_chatwoot_signature=None,
            x_chatwoot_timestamp=None,
        )

        # Must return raw body without raising HTTPException
        assert result == TEST_BODY
        assert isinstance(result, bytes)
