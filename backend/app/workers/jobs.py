import logging
import tempfile
import time
import uuid
from pathlib import Path

from pydantic import SecretStr
from sqlalchemy import select

from app.core.config import get_settings
from app.core.errors import ExecutionStopped, TranslationError
from app.core.secrets import decrypt_key
from app.db.session import session_factory
from app.models.entities import File, Task
from app.services.storage import storage_path, validate_pdf
from app.services.tasks import enqueue
from app.translators.pdf2zh import PDF2ZHTranslator
from app.workers.celery_app import celery_app

logger = logging.getLogger("papertrans")


def retry_delay(attempts: int) -> float:
    return min(300, get_settings().retry_base * 2 ** (attempts - 1))


def fail_or_retry(task: Task, code: str, retryable: bool) -> None:
    task.error = code
    task.lease_token, task.lease_until = None, 0
    task.updated_at = time.time()
    if retryable and task.attempts < get_settings().max_attempts:
        task.status, task.stage = "PENDING", "retry_wait"
        task.next_dispatch = time.time() + retry_delay(task.attempts)
    else:
        task.status, task.stage = "FAILED", "failed"


def translator():
    cfg = get_settings()
    if cfg.test_mode and cfg.translator == "fake":
        from tests.fake import FakeTranslator

        return FakeTranslator()
    return PDF2ZHTranslator()


def execute(task_id: str, generation: int, engine=None) -> None:
    cfg = get_settings()
    token = str(uuid.uuid4())
    with session_factory()() as db:
        task = db.scalar(select(Task).where(Task.id == task_id).with_for_update())
        if (
            task is None
            or task.generation != generation
            or task.status != "PENDING"
            or task.next_dispatch > time.time()
        ):
            return
        task.status, task.stage = "RUNNING", "preparing"
        task.lease_token, task.lease_until = token, time.time() + cfg.lease_seconds
        task.attempts += 1
        task.updated_at = time.time()
        source = storage_path(db.get(File, task.file_id).path)
        options = dict(task.options)
        encrypted_api_key = task.encrypted_api_key
        db.commit()
    started = time.monotonic()

    def heartbeat(stage: str) -> None:
        with session_factory()() as db:
            live = db.scalar(select(Task).where(Task.id == task_id).with_for_update())
            if (
                live.lease_token != token
                or live.status != "RUNNING"
                or live.lease_until < time.time()
            ):
                raise ExecutionStopped()
            live.stage, live.updated_at = stage, time.time()
            live.lease_until = time.time() + cfg.lease_seconds
            db.commit()

    try:
        if encrypted_api_key:
            options["_api_key"] = SecretStr(decrypt_key(encrypted_api_key))
        temporary_root = storage_path("tmp")
        temporary_root.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory(prefix=f"{task_id}-", dir=temporary_root) as directory:
            result = (engine or translator()).translate(source, Path(directory), options, heartbeat)
            heartbeat("saving")
            validate_pdf(result)
            with session_factory()() as db:
                live = db.scalar(select(Task).where(Task.id == task_id).with_for_update())
                if live.lease_token != token or live.status != "RUNNING":
                    raise ExecutionStopped()
                # fencing token 也用于结果文件名，旧 Worker 无法覆盖新结果。
                relative = f"results/{task_id}/{token}.pdf"
                destination = storage_path(relative)
                destination.parent.mkdir(parents=True, exist_ok=True)
                result.replace(destination)
                live.result_path, live.status, live.stage = relative, "SUCCESS", "completed"
                live.error, live.lease_token, live.lease_until = None, None, 0
                live.duration += time.monotonic() - started
                live.updated_at = time.time()
                db.commit()
    except ExecutionStopped:
        logger.info("execution_stopped", extra={"task_id": task_id})
    except Exception as exc:
        code = exc.code if isinstance(exc, TranslationError) else "worker_error"
        retryable = isinstance(exc, TranslationError) and exc.retryable
        with session_factory()() as db:
            live = db.scalar(select(Task).where(Task.id == task_id).with_for_update())
            if live.lease_token == token and live.status == "RUNNING":
                live.duration += time.monotonic() - started
                fail_or_retry(live, code, retryable)
                db.commit()
        logger.warning("translation_failed", extra={"task_id": task_id, "error_code": code})


@celery_app.task(name="papertrans.translate")
def translate_task(task_id: str, generation: int) -> None:
    execute(task_id, generation)


@celery_app.task(name="papertrans.reconcile")
def reconcile() -> None:
    now = time.time()
    # 每个任务单独加锁，避免长事务；多个恢复者允许重复发布，消费端只认租约。
    with session_factory()() as db:
        ids = db.scalars(
            select(Task.id)
            .where(
                ((Task.status == "RUNNING") & (Task.lease_until < now))
                | (
                    (Task.status == "PENDING")
                    & (Task.next_dispatch <= now)
                    & (Task.dispatched_at < now - 30)
                )
            )
            .limit(500)
        ).all()
    for task_id in ids:
        dispatch = None
        with session_factory()() as db:
            task = db.scalar(select(Task).where(Task.id == task_id).with_for_update())
            if task.status == "RUNNING" and task.lease_until < now:
                fail_or_retry(task, "worker_lease_expired", True)
            if task.status == "PENDING" and task.next_dispatch <= now:
                task.dispatched_at = now
                dispatch = (task.id, task.generation)
            db.commit()
        if dispatch:
            enqueue(*dispatch)
