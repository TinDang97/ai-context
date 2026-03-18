import os
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse

from logging_config import configure_logging
from middleware.correlation import setup_correlation_middleware
from procrastinate_app import app as procrastinate_app
from routers import analytics, assist, conversations, langflow_callback, webhooks
from services.pg_notify import PostgresListener


@asynccontextmanager
async def lifespan(app: FastAPI):
    """FastAPI lifespan: start/stop PostgresListener and Procrastinate app.

    PostgresListener uses a dedicated asyncpg connection (separate from SQLAlchemy pool)
    for LISTEN/NOTIFY fan-out to SSE clients. Stored as app.state.pg_listener so routers
    can access it via request.app.state.pg_listener.

    Procrastinate app must be opened so routers can call defer_async() to enqueue tasks.

    DSN format: asyncpg requires 'postgresql://' — strip 'postgresql+asyncpg://' if present.
    """
    configure_logging()  # Must be first — all subsequent logs are structured
    dsn = os.environ.get("DATABASE_URL", "postgresql://localhost/aicontext")
    if dsn.startswith("postgresql+asyncpg://"):
        dsn = dsn.replace("postgresql+asyncpg://", "postgresql://", 1)
    pg_listener = PostgresListener()
    await pg_listener.start(dsn)
    app.state.pg_listener = pg_listener
    async with procrastinate_app.open_async():
        yield
    await pg_listener.stop()


app = FastAPI(lifespan=lifespan)

# CORS middleware — explicit origin allowlist from env var (never wildcard)
_cors_origins = [
    o.strip()
    for o in os.getenv("CORS_ORIGINS", "http://localhost:3000").split(",")
]
app.add_middleware(
    CORSMiddleware,
    allow_origins=_cors_origins,
    allow_credentials=True,
    allow_methods=["GET", "POST", "PUT", "DELETE", "OPTIONS"],
    allow_headers=["*"],
)

# X-Request-ID correlation middleware — reads header from Traefik, binds to structlog context
setup_correlation_middleware(app)

app.include_router(webhooks.router)
app.include_router(assist.router)
app.include_router(langflow_callback.router)
app.include_router(conversations.router)
app.include_router(analytics.router)

STATIC_DIR = Path(__file__).parent / "static"


@app.get("/health")
async def health():
    return {"status": "healthy"}


@app.get("/spike/dashboard")
async def spike_dashboard():
    return FileResponse(STATIC_DIR / "spike" / "dashboard.html", media_type="text/html")
