"""End-to-end validation tests confirming zero Redis dependency.

This module serves as the final integration checkpoint for the Redis elimination:
1. TestZeroRedisImports  — AST-scan all .py files for forbidden imports
2. TestDependencyAudit   — pyproject.toml contains no redis/celery in dependencies
3. TestWebhookIngestionE2E — POST /api/v1/webhooks/ingest validates dedup + task dispatch
4. TestAssistSSEE2E       — GET /api/v1/assist/{id}/stream validates SSE content-type
"""
import ast
import base64
import json
import time
import tomllib
from contextlib import asynccontextmanager
from datetime import datetime, timezone
from pathlib import Path
from unittest.mock import AsyncMock, MagicMock, patch

import jwt

import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine
from sqlalchemy.orm import sessionmaker

from main import app

# ---------------------------------------------------------------------------
# Paths
# ---------------------------------------------------------------------------

_FASTAPI_ROOT = Path(__file__).parent.parent
_PRODUCTION_DIRS = ["services", "routers", "tasks", "schemas", "db"]
_FORBIDDEN_MODULES = {"redis", "celery", "fakeredis"}


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _collect_py_files(*base_dirs: str) -> list[Path]:
    """Return all .py files under the given subdirectories of _FASTAPI_ROOT."""
    files: list[Path] = []
    for dirname in base_dirs:
        dirpath = _FASTAPI_ROOT / dirname
        if dirpath.exists():
            files.extend(
                p for p in dirpath.rglob("*.py") if "__pycache__" not in str(p)
            )
    return files


def _collect_test_py_files() -> list[Path]:
    """Return all .py files under fastapi/tests/, excluding __pycache__."""
    tests_dir = _FASTAPI_ROOT / "tests"
    return [p for p in tests_dir.rglob("*.py") if "__pycache__" not in str(p)]


def _scan_forbidden_imports(files: list[Path]) -> list[tuple[str, str]]:
    """Return list of (file_path, module_name) for any forbidden import found.

    Checks both ``import X`` and ``from X import Y`` forms via AST.
    A module is forbidden if it equals or starts with a forbidden module name
    (e.g. ``redis.asyncio`` is caught by the ``redis`` check).
    """
    violations: list[tuple[str, str]] = []
    for filepath in files:
        try:
            tree = ast.parse(filepath.read_text())
        except SyntaxError:
            continue
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                for alias in node.names:
                    root = alias.name.split(".")[0]
                    if root in _FORBIDDEN_MODULES:
                        violations.append((str(filepath), alias.name))
            elif isinstance(node, ast.ImportFrom):
                if node.module:
                    root = node.module.split(".")[0]
                    if root in _FORBIDDEN_MODULES:
                        violations.append((str(filepath), node.module))
    return violations


@asynccontextmanager
async def _make_test_session_ctx():
    """Yield an in-memory SQLite AsyncSession with all tables created."""
    from db.models import Base

    engine = create_async_engine("sqlite+aiosqlite:///:memory:", echo=False)
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    factory = sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)
    async with factory() as session:
        yield session
    await engine.dispose()


async def _override_get_db_session():
    """FastAPI dependency override yielding an in-memory SQLite session."""
    async with _make_test_session_ctx() as session:
        yield session


def _valid_message_created_payload(event_id: str = "e2e-evt-001") -> dict:
    return {
        "event_id": event_id,
        "platform": "chatwoot",
        "event_type": "message_created",
        "conversation_id": "conv-e2e-1",
        "contact": {"id": "contact-42", "name": "Alice", "email": "alice@example.com"},
        "channel": "Channel::Email",
        "content": "Need e2e help",
        "attachments": [],
        "occurred_at": datetime.now(tz=timezone.utc).isoformat(),
        "raw": {},
    }


# ---------------------------------------------------------------------------
# Class 1: Zero Redis imports in production code and test files
# ---------------------------------------------------------------------------


class TestZeroRedisImports:
    """AST-scan confirms zero redis/celery/fakeredis imports across the codebase."""

    def test_production_code_has_zero_forbidden_imports(self):
        """No .py file in services/, routers/, tasks/, schemas/, db/ imports redis or celery."""
        files = _collect_py_files(*_PRODUCTION_DIRS)
        assert files, "Expected production .py files to exist under production directories"

        violations = _scan_forbidden_imports(files)
        relative_violations = [(str(Path(f).relative_to(_FASTAPI_ROOT)), m) for f, m in violations]

        assert violations == [], (
            f"Forbidden imports found in production code:\n"
            + "\n".join(f"  {f}: import {m}" for f, m in relative_violations)
        )

    def test_test_files_have_zero_forbidden_imports(self):
        """No .py file under tests/ imports redis, celery, or fakeredis."""
        files = _collect_test_py_files()
        assert files, "Expected test .py files to exist under tests/"

        violations = _scan_forbidden_imports(files)
        relative_violations = [(str(Path(f).relative_to(_FASTAPI_ROOT)), m) for f, m in violations]

        assert violations == [], (
            f"Forbidden imports found in test files:\n"
            + "\n".join(f"  {f}: import {m}" for f, m in relative_violations)
        )


# ---------------------------------------------------------------------------
# Class 2: pyproject.toml dependency audit
# ---------------------------------------------------------------------------


class TestDependencyAudit:
    """pyproject.toml contains no redis, celery, or fakeredis in any dependency list."""

    def _load_toml(self) -> dict:
        pyproject = _FASTAPI_ROOT / "pyproject.toml"
        return tomllib.loads(pyproject.read_text())

    def test_project_dependencies_are_redis_free(self):
        """[project].dependencies list contains no redis/celery/fakeredis package."""
        data = self._load_toml()
        deps: list[str] = data.get("project", {}).get("dependencies", [])
        forbidden_found = [
            d for d in deps if any(fb in d.lower() for fb in _FORBIDDEN_MODULES)
        ]
        assert forbidden_found == [], (
            f"Forbidden packages found in [project].dependencies: {forbidden_found}"
        )

    def test_dev_dependencies_are_redis_free(self):
        """[tool.uv].dev-dependencies list contains no redis/celery/fakeredis package."""
        data = self._load_toml()
        dev_deps: list[str] = data.get("tool", {}).get("uv", {}).get("dev-dependencies", [])
        forbidden_found = [
            d for d in dev_deps if any(fb in d.lower() for fb in _FORBIDDEN_MODULES)
        ]
        assert forbidden_found == [], (
            f"Forbidden packages found in [tool.uv].dev-dependencies: {forbidden_found}"
        )


# ---------------------------------------------------------------------------
# Class 3: Webhook ingestion E2E
# ---------------------------------------------------------------------------


class TestWebhookIngestionE2E:
    """Webhook POST /api/v1/webhooks/ingest validates dedup + task dispatch."""

    async def test_ingest_returns_200(self):
        """POST /api/v1/webhooks/ingest with valid payload returns 200."""
        payload = _valid_message_created_payload()

        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as ac:
            with (
                patch("routers.webhooks.buffer_message_task") as mock_buf,
                patch("routers.webhooks.generate_assist") as mock_assist,
                patch("routers.webhooks.is_duplicate", return_value=False),
            ):
                mock_buf.defer_async = AsyncMock()
                mock_assist.defer_async = AsyncMock()
                response = await ac.post(
                    "/api/v1/webhooks/ingest",
                    content=json.dumps(payload),
                    headers={"Content-Type": "application/json"},
                )

        assert response.status_code == 200

    async def test_ingest_dispatches_buffer_task(self):
        """POST with message_created calls buffer_message_task.defer_async with correct args."""
        payload = _valid_message_created_payload(event_id="e2e-evt-dispatch")

        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as ac:
            with (
                patch("routers.webhooks.buffer_message_task") as mock_buf,
                patch("routers.webhooks.generate_assist") as mock_assist,
                patch("routers.webhooks.is_duplicate", return_value=False),
            ):
                mock_buf.defer_async = AsyncMock()
                mock_assist.defer_async = AsyncMock()
                await ac.post(
                    "/api/v1/webhooks/ingest",
                    content=json.dumps(payload),
                    headers={"Content-Type": "application/json"},
                )

        mock_buf.defer_async.assert_called_once_with(
            conversation_id="conv-e2e-1",
            content="Need e2e help",
            contact_id="contact-42",
            channel="Channel::Email",
            email="alice@example.com",
            name="Alice",
        )

    async def test_ingest_dedup_stores_record(self):
        """POST with unique event_id stores a dedup record in webhook_dedup table.

        Uses a shared single-connection engine (check_same_thread=False) so that
        the request session and the verification session both see committed data.
        The override commits the session after the request completes (flush alone
        is not visible across sessions on in-memory SQLite).
        """
        from routers.webhooks import _get_db_session
        from db.models import Base, WebhookDedup
        from sqlalchemy import select, event as sa_event
        from sqlalchemy.pool import StaticPool

        payload = _valid_message_created_payload(event_id="e2e-dedup-check")

        # StaticPool + single connection URL: all sessions share one physical connection
        engine = create_async_engine(
            "sqlite+aiosqlite:///:memory:",
            echo=False,
            connect_args={"check_same_thread": False},
            poolclass=StaticPool,
        )
        async with engine.begin() as conn:
            await conn.run_sync(Base.metadata.create_all)
        factory = sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)

        async def _persistent_session():
            async with factory() as session:
                yield session
                # Commit so is_duplicate's flush becomes visible to verify query
                await session.commit()

        app.dependency_overrides[_get_db_session] = _persistent_session
        try:
            async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as ac:
                with (
                    patch("routers.webhooks.buffer_message_task") as mock_buf,
                    patch("routers.webhooks.generate_assist") as mock_assist,
                ):
                    mock_buf.defer_async = AsyncMock()
                    mock_assist.defer_async = AsyncMock()
                    response = await ac.post(
                        "/api/v1/webhooks/ingest",
                        content=json.dumps(payload),
                        headers={"Content-Type": "application/json"},
                    )
        finally:
            app.dependency_overrides.pop(_get_db_session, None)

        assert response.status_code == 200

        # Verify dedup record was committed — query via fresh session on same engine
        async with factory() as verify_session:
            result = await verify_session.execute(
                select(WebhookDedup).where(WebhookDedup.event_id == "e2e-dedup-check")
            )
            row = result.scalar_one_or_none()

        await engine.dispose()
        assert row is not None, "webhook_dedup row not found for event_id e2e-dedup-check"


# ---------------------------------------------------------------------------
# Auth helpers for Phase 25 SSE cookie auth (RBAC-07)
# ---------------------------------------------------------------------------

_TEST_JWT_SECRET = "test-jwt-secret-minimum-32-chars-xxxxxxxxxxxxxxxx"


def _make_sse_session_cookie() -> dict:
    """Generate a valid Supabase session cookie for SSE stream auth.

    RBAC-07: SSE uses cookie-based auth; EventSource cannot send Authorization headers.
    """
    now = int(time.time())
    access_token_payload = {
        "sub": "test-user-uuid",
        "email": "test@example.com",
        "role": "authenticated",
        "aud": "authenticated",
        "iat": now,
        "exp": now + 3600,
        "app_metadata": {"user_role": "agent"},
    }
    access_token = jwt.encode(access_token_payload, _TEST_JWT_SECRET, algorithm="HS256")
    session_data = json.dumps({"access_token": access_token, "refresh_token": "refresh-xyz"})
    encoded = base64.urlsafe_b64encode(session_data.encode()).decode().rstrip("=")
    return {"sb-localhost-auth-token": encoded}


# ---------------------------------------------------------------------------
# Class 4: Assist SSE E2E
# ---------------------------------------------------------------------------


class TestAssistSSEE2E:
    """GET /api/v1/assist/{id}/stream validates SSE content-type with mocked PostgresListener."""

    async def test_sse_endpoint_returns_text_event_stream(self):
        """GET /api/v1/assist/test-conv-123/stream returns content-type: text/event-stream."""

        async def _mock_generator(*args, **kwargs):
            yield {"data": '{"type": "assist_update", "content": "hello"}', "event": "assist_update"}

        pg_listener_mock = MagicMock()
        pg_listener_mock.subscribe = AsyncMock(return_value=__import__("asyncio").Queue())
        pg_listener_mock.unsubscribe = AsyncMock()
        app.state.pg_listener = pg_listener_mock

        with patch("routers.assist.assist_event_generator", side_effect=_mock_generator):
            async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as ac:
                async with ac.stream("GET", "/api/v1/assist/test-conv-123/stream", cookies=_make_sse_session_cookie()) as response:
                    assert response.status_code == 200
                    assert "text/event-stream" in response.headers.get("content-type", ""), (
                        f"Expected text/event-stream, got: {response.headers.get('content-type')}"
                    )

    async def test_sse_endpoint_disables_nginx_buffering(self):
        """SSE endpoint sets X-Accel-Buffering: no to disable Nginx proxy buffering."""

        async def _mock_generator(*args, **kwargs):
            yield {"data": '{"type": "ping"}', "event": "ping"}

        pg_listener_mock = MagicMock()
        pg_listener_mock.subscribe = AsyncMock(return_value=__import__("asyncio").Queue())
        pg_listener_mock.unsubscribe = AsyncMock()
        app.state.pg_listener = pg_listener_mock

        with patch("routers.assist.assist_event_generator", side_effect=_mock_generator):
            async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as ac:
                async with ac.stream("GET", "/api/v1/assist/test-conv-123/stream", cookies=_make_sse_session_cookie()) as response:
                    assert response.headers.get("x-accel-buffering") == "no", (
                        f"Expected X-Accel-Buffering: no, got: {response.headers.get('x-accel-buffering')}"
                    )

    async def test_sse_endpoint_passes_conversation_id_to_generator(self):
        """assist_event_generator is called with the conversation_id from the URL path."""
        captured_args: list = []

        async def _capturing_generator(*args, **kwargs):
            captured_args.extend(args)
            yield {"data": "{}", "event": "assist_update"}

        pg_listener_mock = MagicMock()
        pg_listener_mock.subscribe = AsyncMock(return_value=__import__("asyncio").Queue())
        pg_listener_mock.unsubscribe = AsyncMock()
        app.state.pg_listener = pg_listener_mock

        with patch("routers.assist.assist_event_generator", side_effect=_capturing_generator):
            async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as ac:
                async with ac.stream("GET", "/api/v1/assist/test-conv-999/stream", cookies=_make_sse_session_cookie()) as response:
                    assert response.status_code == 200

        assert captured_args, "Generator was never called"
        assert captured_args[0] == "test-conv-999", (
            f"Expected conversation_id 'test-conv-999', got '{captured_args[0]}'"
        )
