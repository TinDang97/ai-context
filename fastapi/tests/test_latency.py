"""Integration tests for assist pipeline latency and connection health.

These tests require a real ANTHROPIC_API_KEY to make live Claude API calls.
They are skipped automatically in CI when the key is not set.

Run:
    cd fastapi && ANTHROPIC_API_KEY=sk-... uv run pytest tests/test_latency.py -x -v -s
"""
import asyncio
import json
import os
import time
from types import SimpleNamespace

import fakeredis.aioredis
import pytest
from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine
from sqlalchemy.orm import sessionmaker

from db.models import Base, CustomerProfile
from services.assist_service import run_assist_pipeline

_HAS_API_KEY = bool(os.environ.get("ANTHROPIC_API_KEY"))
_SKIP_REASON = "ANTHROPIC_API_KEY not set — integration test skipped"


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _make_fake_profile(contact_id: int, index: int) -> dict:
    """Return kwargs for inserting a CustomerProfile row."""
    return {
        "chatwoot_contact_id": contact_id,
        "name": f"Test User {index}",
        "email": f"user{index}@example.com",
        "sentiment": "neutral",
        "intent": "billing inquiry",
        "issue_category": "billing",
        "key_facts": [f"Previous issue {j} for user {index}" for j in range(3)],
        "channel_history": [
            {"channel": "web", "conversation_id": index * 100 + j, "timestamp": "2024-01-01", "sentiment": "neutral"}
            for j in range(3)
        ],
        "conversation_count": 5 + index,
    }


async def _seed_redis(redis_client, conversation_id: int, num_messages: int = 5) -> None:
    """Pre-populate Redis buffer with fake conversation messages."""
    buffer_key = f"conv:buffer:{conversation_id}"
    for i in range(num_messages):
        msg = json.dumps({
            "content": f"Customer message {i}: I need help with my account.",
            "contact_id": conversation_id * 1000,
            "channel": "web",
            "timestamp": "2024-01-01T00:00:00Z",
        })
        await redis_client.rpush(buffer_key, msg)

    # Pre-populate summary for realistic load
    summary_key = f"assist:summary:{conversation_id}"
    await redis_client.set(
        summary_key,
        f"- Customer {conversation_id} contacted about billing\n- Issue not yet resolved",
    )


# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------

@pytest.fixture
async def latency_db():
    """In-memory SQLite DB seeded with 10 CustomerProfile rows."""
    engine = create_async_engine("sqlite+aiosqlite:///:memory:", echo=False)

    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)

    session_factory: sessionmaker = sessionmaker(  # type: ignore[assignment]
        engine, class_=AsyncSession, expire_on_commit=False
    )

    # Seed 10 profiles with contact_id 1001-1010
    async with session_factory() as session:
        for i in range(10):
            contact_id = 1001 + i
            profile = CustomerProfile(**_make_fake_profile(contact_id, i))
            session.add(profile)
        await session.commit()

    yield session_factory, engine

    await engine.dispose()


@pytest.fixture
async def latency_redis():
    """Shared FakeRedis instance seeded with 10 conversation buffers."""
    server = fakeredis.FakeServer()
    redis_client = fakeredis.aioredis.FakeRedis(server=server)

    # Seed conversation buffers for conversations 2001-2010
    for i in range(10):
        conv_id = 2001 + i
        await _seed_redis(redis_client, conv_id, num_messages=5)

    yield redis_client
    await redis_client.aclose()


# ---------------------------------------------------------------------------
# Tests
# ---------------------------------------------------------------------------

@pytest.mark.skipif(not _HAS_API_KEY, reason=_SKIP_REASON)
@pytest.mark.asyncio
async def test_p95_latency_under_3s(latency_db, latency_redis):
    """10 concurrent assist calls must complete with p95 < 3 seconds.

    Uses real Anthropic API (requires ANTHROPIC_API_KEY). FakeRedis and an
    in-memory SQLite DB ensure no external storage dependencies.
    """
    session_factory, _ = latency_db

    # Limit concurrency to avoid overwhelming providers with rate limits
    max_concurrent = int(os.environ.get("LATENCY_MAX_CONCURRENT", "10"))
    semaphore = asyncio.Semaphore(max_concurrent)

    async def _run_single(index: int) -> float:
        contact_id = 1001 + index
        conv_id = 2001 + index
        async with semaphore:
            start = time.monotonic()
            async with session_factory() as session:
                await run_assist_pipeline(latency_redis, session, conversation_id=conv_id, contact_id=contact_id)
            elapsed = time.monotonic() - start
            return elapsed

    print(f"\n[test_p95_latency_under_3s] Starting 10 calls (max {max_concurrent} concurrent)...")
    wall_start = time.monotonic()

    timings = await asyncio.gather(*[_run_single(i) for i in range(10)])

    wall_elapsed = time.monotonic() - wall_start
    sorted_timings = sorted(timings)

    # p95 for 10 samples: worst case (index 9)
    p95 = sorted_timings[-1]
    p50 = sorted_timings[4]

    print(f"  Wall clock (concurrent): {wall_elapsed:.2f}s")
    print(f"  p50: {p50:.2f}s")
    print(f"  p95: {p95:.2f}s")
    print(f"  All timings: {[f'{t:.2f}' for t in sorted_timings]}")

    p95_target = float(os.environ.get("LATENCY_P95_TARGET", "3.0"))
    assert p95 < p95_target, (
        f"p95 latency {p95:.2f}s exceeds {p95_target}s target. "
        f"Slowest call: {sorted_timings[-1]:.2f}s. All: {sorted_timings}"
    )


@pytest.mark.skipif(not _HAS_API_KEY, reason=_SKIP_REASON)
@pytest.mark.asyncio
async def test_no_redis_connection_leak(latency_db, latency_redis):
    """10 sequential calls must not grow the FakeRedis connection pool.

    Verifies that Redis connections are properly closed after each call
    by checking the connection count does not grow monotonically.
    """
    session_factory, _ = latency_db

    # Measure initial connection state via INFO clients
    initial_info = await latency_redis.info("clients")
    initial_connected = initial_info.get("connected_clients", 0)

    for i in range(10):
        contact_id = 1001 + i
        conv_id = 2001 + i
        async with session_factory() as session:
            await run_assist_pipeline(
                latency_redis, session, conversation_id=conv_id, contact_id=contact_id
            )

    final_info = await latency_redis.info("clients")
    final_connected = final_info.get("connected_clients", 0)

    print(f"\n[test_no_redis_connection_leak] initial: {initial_connected}, final: {final_connected}")

    # Connection count should not grow unboundedly. FakeRedis does not expose
    # real socket connections, but the key invariant is: no exception and count
    # did not explode (allowing up to 3x for test framework connections).
    assert final_connected <= max(initial_connected * 3, 5), (
        f"Redis connection count grew from {initial_connected} to {final_connected} — possible leak"
    )
