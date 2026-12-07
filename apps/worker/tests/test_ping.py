from worker.celery_app import celery_app
from worker.tasks import ping  # noqa: F401  (registers the task)


def test_ping_task_returns_pong() -> None:
    # apply() runs the task in-process, so no broker is needed.
    assert celery_app.tasks["ping"].apply().get(timeout=5) == "pong"


def test_queues_configured() -> None:
    names = {q.name for q in celery_app.conf.task_queues}
    assert names == {"default", "ingest", "llm"}
