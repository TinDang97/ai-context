"""Langflow callback endpoint.

Receives Langflow flow results posted back to aictx after a webhook trigger
fire-and-forget cycle. Validates the Bearer token and matches by correlation_id
stored in PostgreSQL by the trigger task.

NOTE: Actual profile upsert / downstream dispatch based on Langflow result is
deferred — the exact Langflow response format is a known gap (documented in
STATE.md). For now, the raw result is stored in the langflow_result table
for downstream consumers. Dispatch logic will be added when the Langflow flow
is configured and the response format is confirmed.
"""
import logging
from datetime import datetime, timezone, timedelta
from typing import Any

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import select, delete
from sqlalchemy.ext.asyncio import AsyncSession

from db.engine import async_session as _async_session_factory
from db.models import LangflowCorrelation, LangflowResult
from services.callback_auth import verify_callback_token

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api/v1/langflow", tags=["langflow"])


async def get_db_session() -> AsyncSession:
    """FastAPI dependency yielding a database session for callback endpoint."""
    async with _async_session_factory() as session:
        yield session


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
    session: AsyncSession = Depends(get_db_session),
):
    """Receive Langflow flow result and store for downstream processing.

    Auth: Bearer token verified against LANGFLOW_CALLBACK_SECRET.

    Flow:
    1. Look up correlation_id in langflow_correlation table.
    2. If not found, raise HTTPException(404).
    3. Delete the row (one-time use — replays return 404).
    4. Store result in langflow_result table.
    5. Commit and return {"status": "ok"}.

    Returns:
        {"status": "ok"} on success.

    Raises:
        HTTPException(404): correlation_id not found in DB (unknown / expired / replayed).
    """
    # Look up and delete in a transaction (one-time use)
    result = await session.execute(
        select(LangflowCorrelation).where(
            LangflowCorrelation.correlation_id == payload.correlation_id
        )
    )
    correlation = result.scalar_one_or_none()

    if correlation is None:
        raise HTTPException(status_code=404, detail="Unknown correlation ID")

    conversation_id = correlation.conversation_id
    contact_id = correlation.contact_id

    # Delete so replayed callbacks return 404
    await session.execute(
        delete(LangflowCorrelation).where(
            LangflowCorrelation.correlation_id == payload.correlation_id
        )
    )

    # Store raw result for downstream consumers
    session.add(LangflowResult(
        correlation_id=payload.correlation_id,
        conversation_id=conversation_id,
        contact_id=contact_id,
        result=payload.result,
        expires_at=datetime.now(timezone.utc) + timedelta(seconds=3600),
    ))

    await session.commit()

    logger.info(
        "langflow_callback: received result for correlation_id=%s conversation=%s contact=%s",
        payload.correlation_id,
        conversation_id,
        contact_id,
    )

    return {"status": "ok"}
