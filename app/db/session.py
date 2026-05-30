from collections.abc import Generator

from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker

from app.core.config import get_settings

_engine = None
_SessionLocal = None
_engine_url = None


def get_engine():
    global _engine, _SessionLocal, _engine_url
    settings = get_settings()
    if _engine is not None and _engine_url != settings.database_url:
        _engine.dispose()
        _engine = None
        _SessionLocal = None

    if _engine is None:
        connect_args = {}
        if settings.database_url.startswith("sqlite"):
            connect_args["check_same_thread"] = False
        _engine = create_engine(
            settings.database_url,
            connect_args=connect_args,
            pool_pre_ping=True,
        )
        _SessionLocal = sessionmaker(
            autocommit=False,
            autoflush=False,
            bind=_engine,
        )
        _engine_url = settings.database_url
    return _engine


def get_session_factory():
    get_engine()
    return _SessionLocal


def get_db_session() -> Generator[Session, None, None]:
    session_factory = get_session_factory()
    db = session_factory()
    try:
        yield db
    finally:
        db.close()
