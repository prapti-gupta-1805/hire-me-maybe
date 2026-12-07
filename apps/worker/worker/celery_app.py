from celery import Celery
from kombu.entity import Queue

from core.config import get_core_settings
from core.logging import configure_logging
from worker.beat_schedule import BEAT_SCHEDULE

settings = get_core_settings()
configure_logging(settings.log_level, settings.log_json)

celery_app = Celery(
    "hiremaybe",
    broker=settings.redis_url,
    backend=settings.redis_url,
    include=["worker.tasks.ping"],
)

celery_app.conf.update(
    task_queues=(
        Queue("default"),
        Queue("ingest"),  # I/O bound: fetching job boards. Run with high concurrency.
        Queue("llm"),  # Rate-limited: every LLM call goes here.
    ),
    task_default_queue="default",
    task_acks_late=True,
    task_reject_on_worker_lost=True,
    worker_prefetch_multiplier=1,
    task_serializer="json",
    result_serializer="json",
    accept_content=["json"],
    result_expires=3600,
    timezone="UTC",
    enable_utc=True,
    broker_connection_retry_on_startup=True,
    beat_schedule=BEAT_SCHEDULE,
)

app = celery_app  # `celery -A worker.celery_app` finds `app`
