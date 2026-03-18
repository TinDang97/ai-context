"""Agent assist REST endpoints.

Provides:
- GET  /api/v1/assist/{conversation_id}/context — context card (cached 60s)
- GET  /api/v1/assist/{conversation_id}/stream  — SSE stream of assist_update events
- POST /api/v1/assist/{conversation_id}/refresh — trigger fresh assist analysis via Langflow/Gemini
"""
import logging
from contextlib import asynccontextmanager

from fastapi import APIRouter, Depends, Header, Request, Response
from sse_starlette.sse import EventSourceResponse

from dependencies.auth import AuthenticatedUser, get_required_user, get_required_user_from_cookie
from services.assist_schemas import ContextCardResponse
from services.assist_service import build_context_card
from services.pg_cache import cache_get, cache_set
from services.sse_hub import assist_event_generator
from tasks.assist import generate_assist

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api/v1/assist")


@asynccontextmanager
async def get_async_session():
    """Yield a short-lived async SQLAlchemy session for request-scoped DB operations."""
    from db.engine import async_session  # noqa: PLC0415 — avoids import-time DB connection

    async with async_session() as session:
        yield session


@router.get("/{conversation_id}/context", response_model=ContextCardResponse)
async def get_context_card(
    conversation_id: str,
    user: AuthenticatedUser = Depends(get_required_user),
) -> ContextCardResponse:
    """Return the context card for a conversation.

    First checks kv_cache at `assist:card:{conversation_id}` (60s TTL).
    On miss, resolves contact_id from ConversationMeta table, queries CustomerProfile
    from DB, assembles card, and caches result.

    Args:
        conversation_id: Chatwoot conversation ID.

    Returns:
        ContextCardResponse with name, channel_history, inferred_tier, past_issue_summary.
    """
    from db.models import ConversationMeta

    cache_key = f"assist:card:{conversation_id}"

    async with get_async_session() as session:
        # Cache hit path — read from kv_cache
        cached = await cache_get(session, cache_key)
        if cached is not None:
            return ContextCardResponse.model_validate_json(cached)

        # Cache miss — resolve contact_id from ConversationMeta table
        meta = await session.get(ConversationMeta, conversation_id)
        contact_id = int(meta.contact_id) if meta and meta.contact_id else conversation_id

        card = await build_context_card(session, contact_id=contact_id)

        # Store in kv_cache with 60s TTL
        await cache_set(session, cache_key, card.model_dump_json(), ttl_seconds=60)

    return card


@router.get("/{conversation_id}/stream")
async def stream_assist(
    request: Request,
    conversation_id: str,
    last_event_id: str | None = Header(None, alias="Last-Event-ID"),
) -> EventSourceResponse:
    """Stream assist_update events for a conversation via Server-Sent Events.

    Subscribes to the PostgresListener channel assist_{conversation_id} (from app.state)
    and streams events to the connected agent browser. Supports reconnect via the
    Last-Event-ID header — replays the last cached response on reconnect (read from pg_cache).

    The X-Accel-Buffering: no header is critical — it disables Nginx proxy buffering
    so SSE frames are flushed immediately to the browser.

    RBAC-07: Cookie auth enforced inline (before EventSourceResponse) because
    EventSource cannot send Authorization headers (W3C spec). Using Depends() here
    would not raise the 401 before the SSE stream starts.

    Args:
        request: FastAPI Request for accessing app.state.pg_listener.
        conversation_id: Chatwoot conversation ID.
        last_event_id: Value of the Last-Event-ID header sent by reconnecting clients.

    Returns:
        EventSourceResponse with assist_update events from PostgreSQL LISTEN/NOTIFY.
        Ping every 15s keeps the connection alive through Nginx proxy timeouts.
    """
    # RBAC-07: Inline cookie auth — must happen before EventSourceResponse construction
    # get_required_user_from_cookie raises HTTPException(401) if cookie absent/invalid
    user = get_required_user_from_cookie(request)  # noqa: F841 — auth enforced, user unused
    pg_listener = request.app.state.pg_listener
    async with get_async_session() as session:
        generator = assist_event_generator(conversation_id, pg_listener, session, last_event_id=last_event_id)
        return EventSourceResponse(
            generator,
            ping=15,
            headers={"X-Accel-Buffering": "no"},
        )


@router.post("/{conversation_id}/refresh")
async def refresh_assist(
    conversation_id: str,
    user: AuthenticatedUser = Depends(get_required_user),
) -> Response:
    """Trigger a fresh assist analysis for a conversation.

    Resolves contact_id from ConversationMeta, then dispatches a generate_assist
    Procrastinate job. The result arrives via the SSE stream (assist_update event).

    Returns 202 Accepted immediately — processing is async.
    """
    from db.models import ConversationMeta  # noqa: PLC0415

    async with get_async_session() as session:
        meta = await session.get(ConversationMeta, conversation_id)
        contact_id = int(meta.contact_id) if meta and meta.contact_id else 0

    await generate_assist.defer_async(
        conversation_id=conversation_id,
        contact_id=contact_id,
    )

    return Response(
        content='{"status":"accepted"}',
        status_code=202,
        media_type="application/json",
    )
