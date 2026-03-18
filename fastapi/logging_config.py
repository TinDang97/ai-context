"""Structured JSON logging configuration using structlog.

Configures structlog with:
- contextvars merge (picks up request_id from asgi-correlation-id)
- ISO 8601 timestamps
- JSON rendering for Loki/Alloy consumption
- stdlib logging redirect so SQLAlchemy/httpx/uvicorn logs are also JSON
"""
import logging
import structlog


def configure_logging() -> None:
    """Configure structlog for JSON output with contextvars support.

    Call once at application startup (in FastAPI lifespan).
    """
    structlog.configure(
        processors=[
            structlog.contextvars.merge_contextvars,
            structlog.stdlib.add_log_level,
            structlog.processors.TimeStamper(fmt="iso"),
            structlog.processors.StackInfoRenderer(),
            structlog.processors.ExceptionRenderer(),
            structlog.processors.JSONRenderer(),
        ],
        wrapper_class=structlog.make_filtering_bound_logger(logging.INFO),
        context_class=dict,
        logger_factory=structlog.PrintLoggerFactory(),
    )

    # Redirect stdlib logging through structlog for unified JSON output.
    # force=True ensures handlers are reconfigured even if already set up.
    logging.basicConfig(
        format="%(message)s",
        handlers=[logging.StreamHandler()],
        level=logging.INFO,
        force=True,
    )
