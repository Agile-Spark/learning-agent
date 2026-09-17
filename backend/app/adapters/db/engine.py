"""SQLAlchemy engine and session factory (sync; MVP-5.1)."""

from __future__ import annotations

from collections.abc import Generator
from contextlib import contextmanager
from typing import Any

from sqlalchemy import Engine, create_engine, text
from sqlalchemy.orm import Session, sessionmaker

from app.core.logging import get_logger

logger = get_logger("learningagent.db")

_engine: Engine | None = None
_session_factory: sessionmaker[Session] | None = None


def init_engine(database_url: str | None, *, echo: bool = False) -> Engine | None:
    """Create the process-wide engine when ``DATABASE_URL`` is set.

    Returns ``None`` when URL is absent (tests / CI Memory path).
    """
    global _engine, _session_factory
    if not database_url:
        _engine = None
        _session_factory = None
        logger.info("db_engine_skipped", extra={"reason": "DATABASE_URL unset"})
        return None

    engine = create_engine(
        database_url,
        pool_pre_ping=True,
        pool_size=5,
        max_overflow=10,
        echo=echo,
    )
    _engine = engine
    _session_factory = sessionmaker(bind=engine, autoflush=False, autocommit=False)
    logger.info("db_engine_ready", extra={"dialect": engine.dialect.name})
    return engine


def get_engine() -> Engine | None:
    return _engine


def get_session_factory() -> sessionmaker[Session] | None:
    return _session_factory


def reset_engine_for_tests() -> None:
    """Dispose engine (tests only)."""
    global _engine, _session_factory
    if _engine is not None:
        _engine.dispose()
    _engine = None
    _session_factory = None


@contextmanager
def session_scope() -> Generator[Session, None, None]:
    """Provide a transactional scope around a series of operations."""
    factory = _session_factory
    if factory is None:
        msg = "Database engine is not initialized (DATABASE_URL missing)"
        raise RuntimeError(msg)
    session = factory()
    try:
        yield session
        session.commit()
    except Exception:
        session.rollback()
        raise
    finally:
        session.close()


def check_database() -> tuple[str, dict[str, Any]]:
    """Probe connectivity. Returns ``(ok|fail|skipped, details)``."""
    if _engine is None:
        return "skipped", {"reason": "DATABASE_URL unset"}
    try:
        with _engine.connect() as conn:
            conn.execute(text("SELECT 1"))
        return "ok", {}
    except Exception as exc:
        return "fail", {"reason": type(exc).__name__}


def alembic_current_revision() -> str | None:
    """Best-effort current Alembic revision (None if unavailable)."""
    if _engine is None:
        return None
    try:
        with _engine.connect() as conn:
            row = conn.execute(
                text("SELECT version_num FROM alembic_version LIMIT 1")
            ).fetchone()
            if row is None:
                return None
            return str(row[0])
    except Exception:
        return None
