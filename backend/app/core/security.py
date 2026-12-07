import time

import jwt
from fastapi import Depends
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from pwdlib import PasswordHash

from app.core.config import get_settings
from app.core.errors import AppError
from app.db.session import session_factory
from app.models.entities import User

password_hash = PasswordHash.recommended()
bearer = HTTPBearer(auto_error=False)


def token_for(user_id: str) -> str:
    cfg = get_settings()
    return jwt.encode(
        {"sub": user_id, "iat": int(time.time()), "exp": int(time.time()) + cfg.jwt_minutes * 60},
        cfg.jwt_secret.get_secret_value(),
        algorithm="HS256",
    )


def current_user(
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer),
) -> User:
    try:
        if credentials is None:
            raise ValueError("missing token")
        payload = jwt.decode(
            credentials.credentials,
            get_settings().jwt_secret.get_secret_value(),
            algorithms=["HS256"],
            options={"require": ["exp", "sub", "iat"]},
        )
        # 认证查询及时归还连接，避免高并发时依赖阶段占满连接池和线程池。
        with session_factory()() as db:
            user = db.get(User, payload["sub"])
            if user is None:
                raise ValueError("unknown user")
            return user
    except (jwt.PyJWTError, ValueError, TypeError) as exc:
        raise AppError(401, "unauthorized", "请登录后重试") from exc
