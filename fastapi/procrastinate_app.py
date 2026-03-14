"""Procrastinate application — PostgreSQL-native async task queue.

Uses PsycopgConnector for production (reads DATABASE_URL).
All task files are registered via import_paths and discovered at worker startup.
"""
import os

import procrastinate

_DATABASE_URL = os.environ.get("DATABASE_URL", "postgresql://localhost/aicontext")


def _get_procrastinate_dsn() -> str:
    """Return procrastinate-compatible DSN from DATABASE_URL.

    Procrastinate uses psycopg (not asyncpg), so the DSN must be plain
    postgresql:// — strip any SQLAlchemy driver suffix.
    """
    dsn = _DATABASE_URL
    if dsn.startswith("postgresql+asyncpg://"):
        dsn = dsn.replace("postgresql+asyncpg://", "postgresql://", 1)
    return dsn


app = procrastinate.App(
    connector=procrastinate.PsycopgConnector(
        conninfo=_get_procrastinate_dsn(),
    ),
    import_paths=[
        "tasks.ingest",
        "tasks.extraction",
        "tasks.assist",
        "tasks.crm",
        "tasks.langflow",
        "tasks.ttl_cleanup",
    ],
)
