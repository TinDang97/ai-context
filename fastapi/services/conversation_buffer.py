"""Redis-backed conversation message accumulator.

Buffers incoming Chatwoot messages per conversation until resolution or idle timeout.
Uses a Redis list for messages (conv:buffer:{conversation_id}) and a Redis hash for
contact metadata (conv:meta:{conversation_id}).
"""
import json
from datetime import datetime, timezone


async def buffer_message(
    redis_client,
    conversation_id: str,
    content: str,
    contact_id: str,
    channel: str,
    email: str = "",
    name: str = "",
) -> None:
    """Append a message to the conversation buffer.

    Stores the message as a JSON string in a Redis list.
    Stores contact metadata in a Redis hash using SET NX — only the first
    message sets metadata to preserve the original contact info.

    Args:
        redis_client: Async Redis client.
        conversation_id: Chatwoot conversation ID.
        content: Message text content.
        contact_id: Chatwoot contact ID of the sender.
        channel: Chatwoot channel type (e.g., "Channel::Email").
        email: Contact email address (optional, only used on first message).
        name: Contact display name (optional, only used on first message).
    """
    buffer_key = f"conv:buffer:{conversation_id}"
    meta_key = f"conv:meta:{conversation_id}"

    message = {
        "content": content,
        "contact_id": contact_id,
        "channel": channel,
        "timestamp": datetime.now(timezone.utc).isoformat(),
    }
    await redis_client.rpush(buffer_key, json.dumps(message))

    # Store contact metadata only if not already set (first message wins)
    # HSETNX sets each field only if it does not exist — safe to call repeatedly
    pipe = redis_client.pipeline()
    pipe.hsetnx(meta_key, "contact_id", str(contact_id))
    pipe.hsetnx(meta_key, "channel", channel)
    pipe.hsetnx(meta_key, "email", email)
    pipe.hsetnx(meta_key, "name", name)
    await pipe.execute()


async def drain_buffer(
    redis_client,
    conversation_id: str,
) -> tuple[list[dict], dict | None]:
    """Atomically read and delete all buffered messages for a conversation.

    Uses a Redis pipeline to LRANGE + DEL the buffer key and HGETALL + DEL
    the meta key in a single round-trip.

    Args:
        redis_client: Async Redis client.
        conversation_id: Chatwoot conversation ID.

    Returns:
        A tuple of (messages, contact_meta):
        - messages: List of message dicts (empty list if no messages).
        - contact_meta: Dict of contact metadata or None if no metadata found.
    """
    buffer_key = f"conv:buffer:{conversation_id}"
    meta_key = f"conv:meta:{conversation_id}"

    pipe = redis_client.pipeline()
    pipe.lrange(buffer_key, 0, -1)
    pipe.delete(buffer_key)
    pipe.hgetall(meta_key)
    pipe.delete(meta_key)
    results = await pipe.execute()

    raw_messages = results[0]  # list of bytes
    raw_meta = results[2]       # dict of bytes -> bytes

    messages = [json.loads(item) for item in raw_messages]

    contact_meta: dict | None = None
    if raw_meta:
        contact_meta = {
            k.decode() if isinstance(k, bytes) else k: v.decode() if isinstance(v, bytes) else v
            for k, v in raw_meta.items()
        }

    return messages, contact_meta
