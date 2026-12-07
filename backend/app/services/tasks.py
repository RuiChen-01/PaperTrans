import hashlib
import json
import logging
import time

from sqlalchemy import func, select, update
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.errors import AppError
from app.models.entities import File, Task, User
from app.services.providers import resolve_profile
from app.services.redis_tools import submission_lock
from app.services.storage import storage_path

ACTIVE = ("PENDING", "RUNNING")
TERMINAL = ("SUCCESS", "FAILED", "CANCELLED")


def fingerprint(sha256: str, options: dict) -> str:
    return hashlib.sha256(
        json.dumps(
            {"sha256": sha256, **options}, sort_keys=True, separators=(",", ":"), ensure_ascii=True
        ).encode()
    ).hexdigest()


def owned(db: Session, task_id: str, user_id: str, lock: bool = False) -> Task:
    query = select(Task).where(Task.id == task_id, Task.user_id == user_id)
    task = db.scalar(query.with_for_update() if lock else query)
    if task is None:
        raise AppError(404, "task_not_found", "任务不存在")
    return task


def valid_result(task: Task) -> bool:
    return bool(task.result_path and storage_path(task.result_path).is_file())


def capacity(db: Session, user_id: str) -> None:
    # 每个用户的提交、重试通过同一行锁串行，防止 COUNT 后并发插入突破配额。
    db.execute(select(User).where(User.id == user_id).with_for_update()).scalar_one()
    # READ COMMITTED 的语句级快照配合用户行锁，无需锁住 Worker 正在更新的任务。
    count = db.scalar(
        select(func.count())
        .select_from(Task)
        .where(Task.user_id == user_id, Task.status.in_(ACTIVE))
    )
    if count >= get_settings().max_active_tasks:
        raise AppError(429, "task_quota", "正在执行的任务数量已达上限")


def enqueue(task_id: str, generation: int) -> None:
    from app.workers.celery_app import celery_app

    try:
        celery_app.send_task("papertrans.translate", args=[task_id, generation], retry=False)
    except Exception:
        # 数据库中的 PENDING 行即持久化发件箱，beat 会再次投递。
        logging.getLogger("papertrans").warning(
            "queue_publish_deferred", extra={"task_id": task_id}
        )


def reset(task: Task) -> None:
    task.status, task.stage, task.error = "PENDING", "queued", None
    task.attempts, task.lease_until, task.next_dispatch = 0, 0, 0
    task.dispatched_at = 0
    task.generation += 1
    task.lease_token, task.result_path = None, None
    task.duration = 0
    task.updated_at = time.time()


def submit(db: Session, user_id: str, data) -> tuple[Task, bool]:
    cfg = get_settings()
    file = db.scalar(select(File).where(File.id == data.file_id, File.user_id == user_id))
    if file is None:
        raise AppError(404, "file_not_found", "文件不存在")
    selected = resolve_profile(db, user_id, data.profile_id, data.model)
    options = {
        "source": data.source,
        "target": data.target,
        "model": selected["model"],
        "engine": cfg.engine_version,
        "endpoint": selected["endpoint"],
        "translator": cfg.translator,
        "adapter": 2 if cfg.translator == "pdf2zh" else 1,
        "output": "mono",
        "threads": 2,
    }
    # 服务默认仍使用原有摘要结构，升级后继续命中已有逻辑任务。
    if selected["provider"] != "default":
        options["provider"] = selected["provider"]
        options["credential_fingerprint"] = selected["credential_fingerprint"]
    key = fingerprint(file.sha256, options)
    # 配置名称和 ID 仅作为任务快照，不影响翻译结果的缓存身份。
    options.update(
        {
            "profile_id": selected["profile_id"],
            "profile_name": selected["profile_name"],
            "provider": selected["provider"],
            "provider_name": selected["provider_name"],
        }
    )
    existing = db.scalar(select(Task).where(Task.user_id == user_id, Task.cache_key == key))
    if existing and existing.status in ACTIVE + ("FAILED", "CANCELLED"):
        db.commit()
        return existing, True
    if existing and existing.status == "SUCCESS" and valid_result(existing):
        # 热缓存无需竞争提交锁；计数使用数据库表达式防止并发丢更新。
        db.execute(
            update(Task).where(Task.id == existing.id).values(cache_hits=Task.cache_hits + 1)
        )
        db.commit()
        db.refresh(existing)
        return existing, True
    with submission_lock(f"{user_id}:{key}"):
        db.execute(select(User).where(User.id == user_id).with_for_update()).scalar_one()
        task = db.scalar(
            select(Task)
            .where(Task.user_id == user_id, Task.cache_key == key)
            .with_for_update()
            .execution_options(populate_existing=True)
        )
        if task and task.status in ACTIVE:
            db.commit()
            return task, True
        if task and task.status == "SUCCESS" and valid_result(task):
            task.cache_hits += 1
            db.commit()
            return task, True
        if task and task.status in ("FAILED", "CANCELLED"):
            db.commit()
            return task, True
        capacity(db, user_id)
        if task:
            reset(task)
            task.encrypted_api_key = selected["encrypted_api_key"]
        else:
            task = Task(
                user_id=user_id,
                file_id=file.id,
                cache_key=key,
                options=options,
                encrypted_api_key=selected["encrypted_api_key"],
            )
            db.add(task)
        db.commit()
    enqueue(task.id, task.generation)
    return task, False


def retry_task(db: Session, user_id: str, task_id: str) -> Task:
    # 与 submit 保持 user -> task 的一致锁顺序。
    db.execute(select(User).where(User.id == user_id).with_for_update()).scalar_one()
    task = owned(db, task_id, user_id, lock=True)
    if task.status not in ("FAILED", "CANCELLED"):
        raise AppError(409, "invalid_transition", "仅失败或取消任务可手动重试")
    capacity(db, user_id)
    reset(task)
    db.commit()
    enqueue(task.id, task.generation)
    return task
