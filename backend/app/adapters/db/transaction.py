"""Shared PostgreSQL transaction boundary for modular application use cases."""

from __future__ import annotations

from collections.abc import Callable
from contextlib import AbstractContextManager
from typing import Self

from sqlalchemy.orm import Session


class PgModuleTransaction(AbstractContextManager["PgModuleTransaction"]):
    """Coordinate multiple module adapters through one SQLAlchemy Session."""

    def __init__(self, session_factory: Callable[[], Session]) -> None:
        self.session = session_factory()
        self._closed = False

    def commit(self) -> None:
        if self._closed:
            return
        try:
            self.session.commit()
        except Exception:
            self.session.rollback()
            raise
        finally:
            self.session.close()
            self._closed = True

    def rollback(self) -> None:
        if self._closed:
            return
        self.session.rollback()
        self.session.close()
        self._closed = True

    def __enter__(self) -> Self:
        return self

    def __exit__(self, exc_type: object, exc: object, traceback: object) -> None:
        if exc_type is None:
            self.commit()
        else:
            self.rollback()

