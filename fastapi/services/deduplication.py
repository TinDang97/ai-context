"""Redis atomic idempotency check for webhook event deduplication."""


async def is_duplicate(redis_client, event_id: str) -> bool:
    """Check whether an event has already been processed.

    Uses an atomic SET NX EX operation to guarantee exactly-once semantics
    across concurrent workers. The key is set with a 24-hour TTL to cover
    typical Chatwoot webhook retry windows.

    Args:
        redis_client: An async Redis client (real or fakeredis in tests).
        event_id: A unique identifier for the webhook event (e.g., Chatwoot
            message or conversation ID).

    Returns:
        False if this is the first time the event_id has been seen (new event).
        True if the event_id was already present (duplicate).
    """
    key = f"webhook:dedup:{event_id}"
    # SET NX EX: returns True if key was set (new), None if key already existed
    result = await redis_client.set(key, "1", nx=True, ex=86400)
    # result is None when the key already existed (duplicate)
    return result is None
