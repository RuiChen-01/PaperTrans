from functools import lru_cache

from sqlalchemy import create_engine
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker

from app.core.config import get_settings


class Base(DeclarativeBase):
    """SQLAlchemy metadata base."""


@lru_cache
def engine():
    url = get_settings().database_url
    options = {"check_same_thread": False, "timeout": 30} if url.startswith("sqlite") else {}
    isolation = {} if url.startswith("sqlite") else {"isolation_level": "READ COMMITTED"}
    return create_engine(url, pool_pre_ping=True, connect_args=options, **isolation)


def session_factory() -> sessionmaker[Session]:
    return sessionmaker(engine(), expire_on_commit=False)


def get_db():
    with session_factory()() as db:
        yield db
