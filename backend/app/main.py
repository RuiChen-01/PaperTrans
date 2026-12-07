import asyncio
import json
import logging
import time
import uuid
from contextlib import asynccontextmanager
from typing import Literal

import redis
from fastapi import Depends, FastAPI, Query, Request, UploadFile
from fastapi import File as FileParam
from fastapi.exceptions import RequestValidationError
from fastapi.responses import FileResponse, JSONResponse, StreamingResponse
from sqlalchemy import func, select, text
from sqlalchemy.exc import IntegrityError, SQLAlchemyError
from sqlalchemy.orm import Session
from starlette.concurrency import run_in_threadpool
from starlette.exceptions import HTTPException

from app.core.config import get_settings
from app.core.errors import AppError
from app.core.security import current_user, password_hash, token_for
from app.db.session import engine, get_db, session_factory
from app.models.entities import File, ModelProfile, Task, User
from app.schemas.api import (
    Credentials,
    ModelConnectionInput,
    ModelProfileInput,
    TaskCreate,
    task_view,
)
from app.services.providers import inspect_connection, owned_profile, profile_view, store_profile
from app.services.redis_tools import client, limit
from app.services.storage import safe_name, save_upload, storage_path
from app.services.tasks import TERMINAL, owned, retry_task, submit, valid_result


class JsonFormatter(logging.Formatter):
    def format(self, record):
        return json.dumps(
            {
                "time": self.formatTime(record),
                "level": record.levelname,
                "event": record.getMessage(),
                **{
                    k: getattr(record, k)
                    for k in ("request_id", "task_id", "error_code", "elapsed_ms")
                    if hasattr(record, k)
                },
            }
        )


logger = logging.getLogger("papertrans")
handler = logging.StreamHandler()
handler.setFormatter(JsonFormatter())
logger.handlers = [handler]
logger.setLevel(logging.INFO)
logger.propagate = False


@asynccontextmanager
async def lifespan(app):
    yield
    client().close()
    engine().dispose()


app = FastAPI(title="PaperTrans", version="0.1.0", lifespan=lifespan)


def error_response(request: Request, status: int, code: str, message: str):
    return JSONResponse(
        status_code=status,
        content={
            "error": {
                "code": code,
                "message": message,
                "request_id": getattr(request.state, "request_id", ""),
            }
        },
        headers={"Retry-After": "5"} if status == 429 else None,
    )


@app.exception_handler(AppError)
async def application_error(request, exc):
    return error_response(request, exc.status, exc.code, exc.message)


@app.exception_handler(RequestValidationError)
async def validation_error(request, exc):
    return error_response(request, 422, "validation_error", "请求参数不符合要求")


@app.exception_handler(HTTPException)
async def http_error(request, exc):
    return error_response(request, exc.status_code, "http_error", "请求无法处理")


@app.exception_handler(redis.RedisError)
@app.exception_handler(SQLAlchemyError)
async def infrastructure_error(request, exc):
    return error_response(request, 503, "infrastructure_unavailable", "基础服务暂不可用")


@app.exception_handler(Exception)
async def unexpected_error(request, exc):
    logger.error("unexpected_error", extra={"request_id": request.state.request_id})
    return error_response(request, 500, "internal_error", "服务内部异常")


@app.middleware("http")
async def request_context(request: Request, call_next):
    # 不回显未经校验的请求头，避免日志注入。
    request.state.request_id = uuid.uuid4().hex
    start = time.monotonic()
    try:
        response = await call_next(request)
    except Exception:
        logger.error("unexpected_error", extra={"request_id": request.state.request_id})
        response = error_response(request, 500, "internal_error", "服务内部异常")
    elapsed = (time.monotonic() - start) * 1000
    response.headers["X-Request-ID"] = request.state.request_id
    logger.info(
        "api_request", extra={"request_id": request.state.request_id, "elapsed_ms": elapsed}
    )
    # 指标故障不影响已经完成的业务请求；无路径标签，避免高基数。
    try:

        def record():
            with client().pipeline() as pipe:
                pipe.hincrby("api:metrics", "requests", 1)
                pipe.hincrbyfloat("api:metrics", "elapsed_ms", elapsed)
                pipe.hincrby("api:metrics", f"http_{response.status_code}", 1)
                pipe.execute()

        await run_in_threadpool(record)
    except redis.RedisError:
        logger.warning("request_metrics_unavailable")
    return response


def auth_limit(request: Request):
    limit(f"auth:{request.client.host if request.client else 'unknown'}")


@app.post("/api/v1/auth/register", status_code=201, dependencies=[Depends(auth_limit)])
def register(data: Credentials, db: Session = Depends(get_db, scope="function")):
    user = User(username=data.username, password_hash=password_hash.hash(data.password))
    db.add(user)
    try:
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise AppError(409, "username_taken", "用户名已存在") from exc
    return {"id": user.id, "username": user.username}


@app.post("/api/v1/auth/login", dependencies=[Depends(auth_limit)])
def login(data: Credentials, db: Session = Depends(get_db, scope="function")):
    user = db.scalar(select(User).where(User.username == data.username))
    # 不存在的用户也执行哈希校验，减轻时间差枚举。
    hashed = user.password_hash if user else DUMMY_HASH
    if not password_hash.verify(data.password, hashed) or user is None:
        raise AppError(401, "invalid_credentials", "用户名或密码错误")
    return {"access_token": token_for(user.id), "token_type": "bearer"}


DUMMY_HASH = password_hash.hash("papertrans-dummy-password")


def api_user(user: User = Depends(current_user)) -> User:
    limit(f"user:{user.id}")
    return user


@app.post("/api/v1/files/upload", status_code=201)
def upload(
    file: UploadFile = FileParam(...),
    user: User = Depends(api_user),
    db: Session = Depends(get_db, scope="function"),
):
    name = safe_name(file.filename or "paper.pdf")
    digest, size, path = save_upload(file, user.id)
    existing = db.scalar(select(File).where(File.user_id == user.id, File.sha256 == digest))
    if existing:
        return {"id": existing.id, "sha256": digest, "size": size, "duplicate": True}
    entity = File(user_id=user.id, sha256=digest, size=size, path=path, name=name)
    db.add(entity)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        entity = db.scalar(select(File).where(File.user_id == user.id, File.sha256 == digest))
        if entity is None:
            raise
    return {"id": entity.id, "sha256": digest, "size": size, "duplicate": False}


@app.post("/api/v1/tasks", status_code=202)
def create_task(
    data: TaskCreate,
    user: User = Depends(api_user),
    db: Session = Depends(get_db, scope="function"),
):
    task, reused = submit(db, user.id, data)
    return {**task_view(task, db.get(File, task.file_id)), "reused": reused}


@app.get("/api/v1/tasks")
def list_tasks(
    offset: int = 0,
    limit_count: int = 20,
    search: str = Query("", max_length=160),
    status: Literal["PENDING", "RUNNING", "SUCCESS", "FAILED", "CANCELLED"] | None = None,
    user: User = Depends(api_user),
    db: Session = Depends(get_db, scope="function"),
):
    if offset < 0 or not 1 <= limit_count <= 100:
        raise AppError(422, "validation_error", "分页参数无效")
    query = select(Task, File).join(File, Task.file_id == File.id).where(Task.user_id == user.id)
    if search:
        query = query.where(File.name.contains(search, autoescape=True))
    if status:
        query = query.where(Task.status == status)
    return [
        task_view(task, file)
        for task, file in db.execute(
            query.order_by(Task.created_at.desc()).offset(offset).limit(limit_count)
        )
    ]


@app.get("/api/v1/tasks/{task_id}")
def get_task(
    task_id: str, user: User = Depends(api_user), db: Session = Depends(get_db, scope="function")
):
    task = owned(db, task_id, user.id)
    return task_view(task, db.get(File, task.file_id))


@app.post("/api/v1/tasks/{task_id}/cancel")
def cancel(
    task_id: str, user: User = Depends(api_user), db: Session = Depends(get_db, scope="function")
):
    task = owned(db, task_id, user.id, lock=True)
    if task.status not in TERMINAL:
        task.status, task.stage, task.error = "CANCELLED", "cancelled", None
        task.lease_token, task.lease_until = None, 0
        task.updated_at = time.time()
        db.commit()
    return task_view(task, db.get(File, task.file_id))


@app.post("/api/v1/tasks/{task_id}/retry", status_code=202)
def retry(
    task_id: str, user: User = Depends(api_user), db: Session = Depends(get_db, scope="function")
):
    task = retry_task(db, user.id, task_id)
    return task_view(task, db.get(File, task.file_id))


def snapshot(task_id: str, user_id: str) -> dict:
    with session_factory()() as db:
        task = owned(db, task_id, user_id)
        return task_view(task, db.get(File, task.file_id))


@app.get("/api/v1/tasks/{task_id}/events")
def events(
    task_id: str,
    request: Request,
    user: User = Depends(api_user),
    db: Session = Depends(get_db, scope="function"),
):
    owned(db, task_id, user.id)
    user_id = user.id
    # StreamingResponse 前关闭请求事务，不让长连接占住数据库连接。
    db.rollback()

    async def stream():
        previous = None
        last_heartbeat = time.monotonic()
        while not await request.is_disconnected():
            try:
                current = await run_in_threadpool(snapshot, task_id, user_id)
            except SQLAlchemyError:
                yield 'event: error\ndata: {"error":"infrastructure_unavailable"}\n\n'
                return
            encoded = json.dumps(current)
            if encoded != previous:
                yield f"event: task\ndata: {encoded}\n\n"
                previous = encoded
            if current["status"] in TERMINAL:
                return
            if time.monotonic() - last_heartbeat >= 15:
                yield ": heartbeat\n\n"
                last_heartbeat = time.monotonic()
            await asyncio.sleep(1)

    return StreamingResponse(
        stream(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )


@app.get("/api/v1/tasks/{task_id}/download")
def download(
    task_id: str, user: User = Depends(api_user), db: Session = Depends(get_db, scope="function")
):
    task = owned(db, task_id, user.id)
    if task.status != "SUCCESS" or not valid_result(task):
        raise AppError(409, "result_unavailable", "翻译结果尚未就绪或已失效")
    return FileResponse(
        storage_path(task.result_path), media_type="application/pdf", filename="translated.pdf"
    )


@app.get("/api/v1/metrics/summary")
def metrics(user: User = Depends(api_user), db: Session = Depends(get_db, scope="function")):
    rows = db.execute(
        select(Task.status, func.count(), func.sum(Task.duration), func.sum(Task.cache_hits))
        .where(Task.user_id == user.id)
        .group_by(Task.status)
    ).all()
    reasons = db.execute(
        select(Task.error, func.count())
        .where(Task.user_id == user.id, Task.error.is_not(None))
        .group_by(Task.error)
    ).all()
    counts = {row[0]: row[1] for row in rows}
    finished = counts.get("SUCCESS", 0) + counts.get("FAILED", 0)
    return {
        "tasks": counts,
        "execution_seconds": sum(row[2] or 0 for row in rows),
        "cache_hits": sum(row[3] or 0 for row in rows),
        "failure_reasons": dict(reasons),
        "success_rate": counts.get("SUCCESS", 0) / finished if finished else None,
    }


@app.get("/health")
def health(db: Session = Depends(get_db, scope="function")):
    db.execute(text("SELECT 1"))
    client().ping()
    return {"status": "ok", "translator": get_settings().translator}


@app.get("/api/v1/config")
def public_config() -> dict:
    """前端所需的公开配置；不暴露密钥、连接串或模型供应商凭据。"""
    cfg = get_settings()
    return {
        "default_model": cfg.default_model,
        "max_upload_bytes": cfg.max_upload_bytes,
        "max_pages": cfg.max_pages,
        "max_active_tasks": cfg.max_active_tasks,
        "translator": cfg.translator,
    }


@app.post("/api/v1/model-configs/discover")
def discover_profile_models(
    data: ModelConnectionInput,
    user: User = Depends(api_user),
    db: Session = Depends(get_db, scope="function"),
) -> dict:
    return inspect_connection(db, user.id, data)


@app.post("/api/v1/model-configs/test-connection")
def test_profile_connection(
    data: ModelConnectionInput,
    user: User = Depends(api_user),
    db: Session = Depends(get_db, scope="function"),
) -> dict:
    return {**inspect_connection(db, user.id, data), "connected": True}


@app.get("/api/v1/model-configs")
def list_model_profiles(
    user: User = Depends(api_user), db: Session = Depends(get_db, scope="function")
) -> list[dict]:
    return [
        profile_view(profile)
        for profile in db.scalars(
            select(ModelProfile)
            .where(ModelProfile.user_id == user.id)
            .order_by(ModelProfile.created_at)
        )
    ]


@app.post("/api/v1/model-configs", status_code=201)
def create_model_profile(
    data: ModelProfileInput,
    user: User = Depends(api_user),
    db: Session = Depends(get_db, scope="function"),
) -> dict:
    db.execute(select(User).where(User.id == user.id).with_for_update()).scalar_one()
    count = db.scalar(
        select(func.count()).select_from(ModelProfile).where(ModelProfile.user_id == user.id)
    )
    if count >= 20:
        raise AppError(429, "profile_quota", "最多保存 20 套模型配置")
    profile = store_profile(db, user.id, data)
    db.commit()
    return profile_view(profile)


@app.put("/api/v1/model-configs/{profile_id}")
def update_model_profile(
    profile_id: str,
    data: ModelProfileInput,
    user: User = Depends(api_user),
    db: Session = Depends(get_db, scope="function"),
) -> dict:
    profile = owned_profile(db, profile_id, user.id)
    store_profile(db, user.id, data, profile)
    profile.updated_at = time.time()
    db.commit()
    return profile_view(profile)


@app.delete("/api/v1/model-configs/{profile_id}")
def delete_model_profile(
    profile_id: str, user: User = Depends(api_user), db: Session = Depends(get_db, scope="function")
) -> dict:
    profile = owned_profile(db, profile_id, user.id)
    db.delete(profile)
    db.commit()
    return {"deleted": True}
