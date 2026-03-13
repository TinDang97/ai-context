"""Celery application configured with Redis broker and task routing."""
import os

from celery import Celery

_redis_url = os.environ.get("REDIS_URL", "redis://localhost:6379")

celery = Celery(
    "ai_context",
    broker=_redis_url,
    backend=_redis_url,
    include=["tasks.ingest", "tasks.extraction", "tasks.assist", "tasks.crm", "tasks.langflow"],
)

celery.conf.update(
    task_serializer="json",
    result_serializer="json",
    accept_content=["json"],
    task_acks_late=True,
    task_reject_on_worker_lost=True,
    task_routes={
        "tasks.ingest.*": {"queue": "ingest"},
        "tasks.extraction.*": {"queue": "extraction"},
        "tasks.assist.*": {"queue": "assist"},
        "tasks.crm.*": {"queue": "crm"},
        "tasks.langflow.*": {"queue": "extraction"},
    },
)
