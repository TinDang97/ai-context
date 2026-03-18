"""Conversations list and detail endpoints for the agent workspace dashboard.

Provides:
- GET /api/v1/conversations — paginated list of active conversations with cursor
- GET /api/v1/conversations/{conversation_id}/detail — full conversation drill-down
  with messages, contact info, channel, and AI analysis in exactly 4 queries.
"""
import base64
import json
import logging
from datetime import datetime, timezone
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy import func, select, tuple_
from sqlalchemy.ext.asyncio import AsyncSession

from db.engine import async_session
from db.models import ConversationBuffer, ConversationMeta, CustomerProfile, KvCache
from dependencies.auth import AuthenticatedUser, get_required_user

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api/v1/conversations", tags=["conversations"])


async def get_db_session():
    """Yield an AsyncSession. Overridden in tests via app.dependency_overrides."""
    async with async_session() as session:
        yield session


# ---------------------------------------------------------------------------
# Cursor helpers
# ---------------------------------------------------------------------------


def encode_cursor(created_at: str, conversation_id: str) -> str:
    """Encode pagination cursor as opaque base64 URL-safe token."""
    payload = json.dumps({"ca": created_at, "cid": conversation_id})
    return base64.urlsafe_b64encode(payload.encode()).decode()


def decode_cursor(cursor: str) -> tuple[str, str]:
    """Decode opaque cursor to (created_at, conversation_id)."""
    payload = json.loads(base64.urlsafe_b64decode(cursor.encode()))
    return payload["ca"], payload["cid"]


# ---------------------------------------------------------------------------
# Response models: conversation list
# ---------------------------------------------------------------------------


class ConversationItem(BaseModel):
    """Single conversation entry for the dashboard conversation list."""

    conversation_id: str
    contact_name: str
    channel: str
    sentiment_label: str | None
    sentiment_trend: str | None = None
    last_message_preview: str
    last_activity: str
    message_count: int


class PaginatedConversations(BaseModel):
    """Paginated response for the conversations list endpoint."""

    items: list[ConversationItem]
    next_cursor: str | None


# ---------------------------------------------------------------------------
# Response models: conversation detail
# ---------------------------------------------------------------------------


class ContactInfo(BaseModel):
    """Contact details for a conversation."""

    name: str
    email: str | None


class MessageItem(BaseModel):
    """Single buffered message within a conversation."""

    role: str
    content: str
    timestamp: str


class ConversationAnalysis(BaseModel):
    """AI-derived analysis fields from kv_cache + customer_profiles."""

    final_sentiment: str | None
    sentiment_intensity: float | None
    sentiment_trend: str | None
    conversation_summary: list[str]
    issue_category: str | None
    intent: str | None
    key_facts: list[str]


class ConversationDetailResponse(BaseModel):
    """Full conversation drill-down payload."""

    conversation_id: str
    contact: ContactInfo
    channel: str
    started_at: str
    message_count: int
    messages: list[MessageItem]
    analysis: ConversationAnalysis


# ---------------------------------------------------------------------------
# Endpoints
# ---------------------------------------------------------------------------


@router.get("", response_model=PaginatedConversations)
async def list_conversations(
    limit: int = 50,
    cursor: Optional[str] = None,
    session: AsyncSession = Depends(get_db_session),
    user: AuthenticatedUser = Depends(get_required_user),
) -> PaginatedConversations:
    """Return paginated conversations sorted by created_at DESC (most recent first).

    Uses cursor-based (keyset) pagination to eliminate N+1 queries. A single query
    with correlated subqueries fetches message counts and last message previews.

    Args:
        limit: Maximum number of items to return per page (default 50).
        cursor: Opaque pagination token from previous page's next_cursor.
        session: Async DB session (injected via Depends, overridable in tests).

    Returns:
        PaginatedConversations with items and next_cursor (null if last page).
    """
    # Correlated subquery for message count per conversation
    message_count_sq = (
        select(func.count(ConversationBuffer.id))
        .where(ConversationBuffer.conversation_id == ConversationMeta.conversation_id)
        .correlate(ConversationMeta)
        .scalar_subquery()
        .label("message_count")
    )

    # Correlated subquery for last message JSON per conversation
    last_message_sq = (
        select(ConversationBuffer.message)
        .where(ConversationBuffer.conversation_id == ConversationMeta.conversation_id)
        .correlate(ConversationMeta)
        .order_by(ConversationBuffer.id.desc())
        .limit(1)
        .scalar_subquery()
        .label("last_message")
    )

    stmt = select(
        ConversationMeta,
        message_count_sq,
        last_message_sq,
    ).order_by(
        ConversationMeta.created_at.desc(),
        ConversationMeta.conversation_id.desc(),
    )

    # Apply cursor filter for keyset pagination
    if cursor is not None:
        cursor_ca, cursor_cid = decode_cursor(cursor)
        # For DESC ordering: next page has (created_at, conversation_id) < (cursor_ca, cursor_cid)
        # SQLite does not support tuple comparison — use explicit OR-based expansion
        stmt = stmt.where(
            (ConversationMeta.created_at < cursor_ca)
            | (
                (ConversationMeta.created_at == cursor_ca)
                & (ConversationMeta.conversation_id < cursor_cid)
            )
        )

    # Fetch limit + 1 to detect if there is a next page
    stmt = stmt.limit(limit + 1)

    result = await session.execute(stmt)
    rows = result.all()

    has_next = len(rows) > limit
    if has_next:
        rows = rows[:limit]

    if not rows:
        return PaginatedConversations(items=[], next_cursor=None)

    # Build items — fetch sentiment from kv_cache (one per row, bounded by limit)
    items: list[ConversationItem] = []
    now = datetime.now(timezone.utc)

    for meta, msg_count, last_msg_raw in rows:
        conv_id = meta.conversation_id

        # Parse last message preview
        last_message_preview = ""
        last_activity = ""
        if last_msg_raw is not None:
            try:
                msg = last_msg_raw if isinstance(last_msg_raw, dict) else json.loads(last_msg_raw)
                content = msg.get("content", "") or ""
                last_message_preview = content[:100]
                last_activity = msg.get("timestamp", "") or ""
            except (json.JSONDecodeError, AttributeError):
                logger.warning("Failed to parse last message for conv %s", conv_id)

        # Fetch sentiment from kv_cache (assist:card:{conv_id})
        sentiment_label: str | None = None
        sentiment_trend: str | None = None
        kv_result = await session.execute(
            select(KvCache.value).where(
                KvCache.key == f"assist:card:{conv_id}",
                (KvCache.expires_at.is_(None)) | (KvCache.expires_at > now),
            )
        )
        card_raw = kv_result.scalar_one_or_none()
        if card_raw is not None:
            try:
                card = json.loads(card_raw)
                sentiment_label = card.get("sentiment", {}).get("label")
                sentiment_trend = card.get("sentiment", {}).get("trend")
            except (json.JSONDecodeError, AttributeError):
                logger.warning("Failed to parse assist:card for conv %s", conv_id)

        items.append(ConversationItem(
            conversation_id=conv_id,
            contact_name=meta.name or "Unknown",
            channel=meta.channel or "unknown",
            sentiment_label=sentiment_label,
            sentiment_trend=sentiment_trend,
            last_message_preview=last_message_preview,
            last_activity=last_activity,
            message_count=msg_count or 0,
        ))

    # Compute next_cursor from the last item in this page
    next_cursor: str | None = None
    if has_next:
        last_meta = rows[-1][0]
        # Use str() rather than isoformat() so the format matches what the DB stores.
        # SQLite stores datetimes as "YYYY-MM-DD HH:MM:SS" (space separator).
        # PostgreSQL returns timezone-aware datetimes; isoformat() works there.
        # str() produces consistent output for both dialects.
        created_at_str = str(last_meta.created_at)
        next_cursor = encode_cursor(created_at_str, last_meta.conversation_id)

    return PaginatedConversations(items=items, next_cursor=next_cursor)


@router.get("/{conversation_id}/detail", response_model=ConversationDetailResponse)
async def get_conversation_detail(
    conversation_id: str,
    session: AsyncSession = Depends(get_db_session),
    user: AuthenticatedUser = Depends(get_required_user),
) -> ConversationDetailResponse:
    """Return full conversation detail: messages, contact info, channel, and AI analysis.

    Uses exactly 4 queries (no N+1):
        Query 1: conversation_meta WHERE conversation_id = id (404 if not found)
        Query 2: conversation_buffer WHERE conversation_id = id ORDER BY id ASC
        Query 3: customer_profiles WHERE chatwoot_contact_id = meta.contact_id
        Query 4: kv_cache.value WHERE key = 'assist:card:{conversation_id}'

    Args:
        conversation_id: The conversation ID to look up.
        session: Async DB session (injected via Depends, overridable in tests).

    Returns:
        ConversationDetailResponse with full conversation data.

    Raises:
        HTTPException(404) if conversation_id not found in conversation_meta.
    """
    # Query 1: conversation meta — 404 if not found
    meta_result = await session.execute(
        select(ConversationMeta).where(ConversationMeta.conversation_id == conversation_id)
    )
    meta = meta_result.scalar_one_or_none()
    if meta is None:
        raise HTTPException(status_code=404, detail=f"Conversation '{conversation_id}' not found")

    # Query 2: all buffer messages ordered by id ASC (not N+1 — single bulk fetch)
    buf_result = await session.execute(
        select(ConversationBuffer)
        .where(ConversationBuffer.conversation_id == conversation_id)
        .order_by(ConversationBuffer.id.asc())
    )
    buf_rows = buf_result.scalars().all()

    messages: list[MessageItem] = []
    for row in buf_rows:
        msg = row.message
        messages.append(MessageItem(
            role=msg.get("role", "customer"),
            content=msg.get("content", ""),
            timestamp=msg.get("timestamp", ""),
        ))

    # Query 3: customer profile by contact_id
    profile: CustomerProfile | None = None
    if meta.contact_id:
        profile_result = await session.execute(
            select(CustomerProfile).where(
                CustomerProfile.chatwoot_contact_id == meta.contact_id
            )
        )
        profile = profile_result.scalar_one_or_none()

    # Query 4: kv_cache assist card
    now = datetime.now(timezone.utc)
    kv_result = await session.execute(
        select(KvCache.value).where(
            KvCache.key == f"assist:card:{conversation_id}",
            (KvCache.expires_at.is_(None)) | (KvCache.expires_at > now),
        )
    )
    card_raw = kv_result.scalar_one_or_none()

    # Build analysis from kv_cache + profile
    final_sentiment: str | None = None
    sentiment_intensity: float | None = None
    sentiment_trend: str | None = None
    conversation_summary: list[str] = []

    if card_raw is not None:
        try:
            card = json.loads(card_raw) if isinstance(card_raw, str) else card_raw
            sentiment_data = card.get("sentiment", {})
            final_sentiment = sentiment_data.get("label")
            raw_intensity = sentiment_data.get("intensity")
            sentiment_intensity = float(raw_intensity) if raw_intensity is not None else None
            sentiment_trend = sentiment_data.get("trend")
            conversation_summary = card.get("conversation_summary", []) or []
        except (json.JSONDecodeError, AttributeError, ValueError):
            logger.warning("Failed to parse assist:card for detail conv %s", conversation_id)

    issue_category: str | None = profile.issue_category if profile else None
    intent: str | None = profile.intent if profile else None
    key_facts: list[str] = (profile.key_facts or []) if profile else []

    analysis = ConversationAnalysis(
        final_sentiment=final_sentiment,
        sentiment_intensity=sentiment_intensity,
        sentiment_trend=sentiment_trend,
        conversation_summary=conversation_summary,
        issue_category=issue_category,
        intent=intent,
        key_facts=key_facts,
    )

    # started_at from meta.created_at or first message timestamp
    started_at = ""
    if meta.created_at is not None:
        started_at = meta.created_at.isoformat() if hasattr(meta.created_at, "isoformat") else str(meta.created_at)
    elif messages:
        started_at = messages[0].timestamp

    contact = ContactInfo(
        name=meta.name or "Unknown",
        email=meta.email or None,
    )

    return ConversationDetailResponse(
        conversation_id=conversation_id,
        contact=contact,
        channel=meta.channel or "unknown",
        started_at=started_at,
        message_count=len(messages),
        messages=messages,
        analysis=analysis,
    )
