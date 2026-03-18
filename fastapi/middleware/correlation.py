"""X-Request-ID middleware using asgi-correlation-id.

Reads X-Request-Id header from Traefik (or generates a UUID if missing).
Binds the correlation ID to structlog context for all log entries in the request.
"""
from asgi_correlation_id import CorrelationIdMiddleware, correlation_id
from fastapi import FastAPI, Request
import structlog


def setup_correlation_middleware(app: FastAPI) -> None:
    """Add CorrelationIdMiddleware and structlog context binding to the app."""
    app.add_middleware(CorrelationIdMiddleware, header_name="X-Request-Id")

    @app.middleware("http")
    async def bind_request_id_to_log(request: Request, call_next):
        structlog.contextvars.clear_contextvars()
        structlog.contextvars.bind_contextvars(request_id=correlation_id.get())
        response = await call_next(request)
        return response
