"""Database engine and session helpers."""
from __future__ import annotations

from collections.abc import Iterator
from pathlib import Path

from sqlalchemy import create_engine, event, inspect, text
from sqlalchemy.engine import Engine
from sqlalchemy.orm import Session, sessionmaker

from app.config import get_settings, normalize_database_url
from app.db.models import Base

_engine: Engine | None = None
_SessionLocal: sessionmaker[Session] | None = None


def _ensure_sqlite_dir(url: str) -> None:
    if url.startswith("sqlite:///") and ":memory:" not in url:
        raw = url.removeprefix("sqlite:///")
        Path(raw).parent.mkdir(parents=True, exist_ok=True)


def init_engine(database_url: str | None = None) -> Engine:
    global _engine, _SessionLocal
    url = normalize_database_url(database_url or get_settings().database_url)
    _ensure_sqlite_dir(url)
    connect_args = {"check_same_thread": False, "timeout": 30} if url.startswith("sqlite") else {}
    pool_kwargs = {} if url.startswith("sqlite") else {"pool_pre_ping": True}
    engine = create_engine(url, connect_args=connect_args, future=True, **pool_kwargs)
    if url.startswith("sqlite"):
        @event.listens_for(engine, "connect")
        def _set_sqlite_pragma(dbapi_conn, _record):
            cur = dbapi_conn.cursor()
            cur.execute("PRAGMA foreign_keys=ON")
            cur.execute("PRAGMA journal_mode=WAL")
            cur.execute("PRAGMA busy_timeout=30000")
            cur.close()
    Base.metadata.create_all(engine)
    _ensure_column_migrations(engine)
    _engine = engine
    _SessionLocal = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)
    return engine


def _ensure_column_migrations(engine: Engine) -> None:
    """Idempotently add newly introduced nullable columns on existing SQLite/PostgreSQL deployments."""
    insp = inspect(engine)
    if "uploads" in insp.get_table_names():
        cols = {c["name"] for c in insp.get_columns("uploads")}
        if "image_bytes" not in cols:
            col_type = "BYTEA" if engine.dialect.name == "postgresql" else "BLOB"
            with engine.begin() as conn:
                conn.execute(text(f"ALTER TABLE uploads ADD COLUMN image_bytes {col_type}"))


def get_engine() -> Engine:
    if _engine is None:
        return init_engine()
    return _engine


def get_session_factory() -> sessionmaker[Session]:
    if _SessionLocal is None:
        init_engine()
    assert _SessionLocal is not None
    return _SessionLocal


def get_db() -> Iterator[Session]:
    db = get_session_factory()()
    try:
        yield db
    finally:
        db.close()
