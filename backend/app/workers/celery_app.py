from celery import Celery

from app.core.config import get_settings

cfg = get_settings()
celery_app = Celery("papertrans", broker=cfg.redis_url, include=["app.workers.jobs"])
celery_app.conf.update(
    task_acks_late=True,
    task_reject_on_worker_lost=True,
    worker_prefetch_multiplier=1,
    task_ignore_result=True,
    broker_connection_retry_on_startup=True,
    broker_connection_timeout=2,
    broker_transport_options={
        "visibility_timeout": cfg.task_timeout + 120,
        "socket_connect_timeout": 2,
        "socket_timeout": 2,
    },
    task_soft_time_limit=cfg.task_timeout + 30,
    task_time_limit=cfg.task_timeout + 60,
    beat_schedule={"recover-durable-outbox": {"task": "papertrans.reconcile", "schedule": 10.0}},
    timezone="UTC",
)
