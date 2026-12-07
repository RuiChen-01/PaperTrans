import time
import uuid
from contextlib import contextmanager
from functools import lru_cache

import redis

from app.core.config import get_settings
from app.core.errors import AppError

UNLOCK = """
if redis.call('GET', KEYS[1]) == ARGV[1] then
  return redis.call('DEL', KEYS[1])
end
return 0
"""
# 使用 Redis 服务端时间，防止应用主机时钟偏移破坏窗口。
RATE = """
local t = redis.call('TIME')
local now = t[1] * 1000 + math.floor(t[2] / 1000)
redis.call('ZREMRANGEBYSCORE', KEYS[1], '-inf', now - tonumber(ARGV[1]))
local n = redis.call('ZCARD', KEYS[1])
if n >= tonumber(ARGV[2]) then return 0 end
redis.call('ZADD', KEYS[1], now, ARGV[3])
redis.call('PEXPIRE', KEYS[1], ARGV[1])
return 1
"""


@lru_cache
def client() -> redis.Redis:
    return redis.Redis.from_url(
        get_settings().redis_url, decode_responses=True, socket_connect_timeout=2, socket_timeout=2
    )


def limit(key: str) -> None:
    cfg = get_settings()
    if not client().eval(
        RATE, 1, f"rate:{key}", cfg.rate_window * 1000, cfg.rate_limit, uuid.uuid4().hex
    ):
        raise AppError(429, "rate_limited", "请求过于频繁，请稍后重试")


@contextmanager
def submission_lock(key: str):
    token = uuid.uuid4().hex
    lock = f"lock:{key}"
    deadline = time.monotonic() + 2
    while not client().set(lock, token, nx=True, ex=10):
        if time.monotonic() >= deadline:
            raise AppError(409, "submission_busy", "相同任务正在提交，请重试")
        time.sleep(0.025)
    try:
        yield
    finally:
        try:
            client().eval(UNLOCK, 1, lock, token)
        except redis.RedisError:
            # 业务事务已提交时不将成功响应改成错误；TTL 会回收锁。
            import logging

            logging.getLogger("papertrans").warning("redis_unlock_unavailable")
