"""Langflow callback endpoint.

Receives Langflow flow results posted back to aictx after a webhook trigger
fire-and-forget cycle. Validates the Bearer token and matches by correlation_id
stored in Redis by the trigger task.

NOTE: Actual profile upsert / downstream dispatch based on Langflow result is
deferred — the exact Langflow response format is a known gap (documented in
STATE.md). For now, the raw result is stored at langflow:result:{correlation_id}
for downstream consumers. Dispatch logic will be added when the Langflow flow
is configured and the response format is confirmed.
"""
import json
import logging
import os
from typing import Any

import redis.asyncio as aioredis
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, ConfigDict, Field

from services.callback_auth import verify_callback_token

logger = logging.getLogger(__name__)

_REDIS_URL = os.environ.get("REDIS_URL", "redis://localhost:6379")

router = APIRouter(prefix="/api/v1/langflow", tags=["langflow"])


async def get_redis():
    """Yield a Redis client. Overridden in tests via app.dependency_overrides."""
    client = aioredis.from_url(_REDIS_URL)
    try:
        yield client
    finally:
        await client.aclose()


class LangflowCallbackPayload(BaseModel):
    """Payload from Langflow flow result callback.

    Uses extra='allow' to tolerate unknown fields in the Langflow response
    envelope — the exact output shape is flow-dependent and not yet pinned.
    """

    model_config = ConfigDict(extra="allow")

    correlation_id: str
    result: dict[str, Any] = Field(default_factory=dict)


@router.post("/callback")
async def langflow_callback(
    payload: LangflowCallbackPayload,
    _token: str = Depends(verify_callback_token),
    redis_client=Depends(get_redis),
):
    """Receive Langflow flow result and store for downstream processing.

    Auth: Bearer token verified against LANGFLOW_CALLBACK_SECRET.

    Returns:
        {"status": "ok"} on success.

    Raises:
        HTTPException(404): correlation_id not found in Redis (unknown / expired).
    """
    cb_key = f"langflow:cb:{payload.correlation_id}"
    raw = await redis_client.get(cb_key)

    if raw is None:
        raise HTTPException(status_code=404, detail="Unknown correlation ID")

    stored_meta = json.loads(raw)
    conversation_id = stored_meta.get("conversation_id")
    contact_id = stored_meta.get("contact_id")

    # One-time use — delete the key so a replayed callback is rejected
    await redis_client.delete(cb_key)

    # Store raw result for downstream consumers (format TBD once Langflow flow is configured)
    result_key = f"langflow:result:{payload.correlation_id}"
    await redis_client.set(
        result_key,
        json.dumps({
            "correlation_id": payload.correlation_id,
            "conversation_id": conversation_id,
            "contact_id": contact_id,
            "result": payload.result,
        }),
        ex=3600,
    )

    logger.info(
        "langflow_callback: received result for correlation_id=%s conversation=%s contact=%s",
        payload.correlation_id,
        conversation_id,
        contact_id,
    )

    return {"status": "ok"}
