"""In-memory learner profile store (T1.2; Postgres later).

Not durable across process restarts — same lifecycle as UserStore / MemorySessionStore.
"""

from __future__ import annotations

import threading
from dataclasses import dataclass, field
from typing import Any


@dataclass
class ProfileRecord:
    """Learner profile projection keyed by user_id."""

    user_id: str
    role: str | None = None
    custom_label: str | None = None
    tech_basics: dict[str, Any] = field(default_factory=dict)
    preferences: dict[str, Any] = field(default_factory=dict)
    socratic_dial_base: str | None = None
    profile_version: int = 0
    profile_json: dict[str, Any] = field(default_factory=dict)
    chat_turns: list[dict[str, Any]] = field(default_factory=list)


class ProfileStore:
    """Process-local profile map used by profile APIs until Learner Store lands."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._profiles: dict[str, ProfileRecord] = {}

    def get(self, user_id: str) -> ProfileRecord | None:
        with self._lock:
            record = self._profiles.get(user_id)
            if record is None:
                return None
            return self._copy(record)

    def get_or_empty(self, user_id: str) -> ProfileRecord:
        with self._lock:
            existing = self._profiles.get(user_id)
            if existing is None:
                return ProfileRecord(user_id=user_id)
            return self._copy(existing)

    def put(self, record: ProfileRecord) -> ProfileRecord:
        with self._lock:
            stored = self._copy(record)
            self._profiles[record.user_id] = stored
            return self._copy(stored)

    def delete_for_user(self, user_id: str) -> bool:
        with self._lock:
            return self._profiles.pop(user_id, None) is not None

    def clear(self) -> None:
        with self._lock:
            self._profiles.clear()

    @staticmethod
    def _copy(record: ProfileRecord) -> ProfileRecord:
        return ProfileRecord(
            user_id=record.user_id,
            role=record.role,
            custom_label=record.custom_label,
            tech_basics=dict(record.tech_basics),
            preferences=dict(record.preferences),
            socratic_dial_base=record.socratic_dial_base,
            profile_version=record.profile_version,
            profile_json=dict(record.profile_json),
            chat_turns=[dict(t) for t in record.chat_turns],
        )


_profile_store: ProfileStore = ProfileStore()
_profile_store_backend: str = "memory"


def get_profile_store_backend() -> str:
    return _profile_store_backend


def init_profile_store(*, database_url: str | None) -> ProfileStore:
    """Use Postgres when DATABASE_URL + engine are ready; else keep Memory."""
    global _profile_store, _profile_store_backend
    from app.adapters.db.engine import get_session_factory
    from app.adapters.db.pg_stores import SqlAlchemyProfileStore

    if database_url and get_session_factory() is not None:
        _profile_store = SqlAlchemyProfileStore()  # type: ignore[assignment]
        _profile_store_backend = "postgres"
        return _profile_store
    if _profile_store_backend != "memory":
        _profile_store = ProfileStore()
    _profile_store_backend = "memory"
    return _profile_store


def get_profile_store() -> ProfileStore:
    return _profile_store


def reset_profile_store_for_tests() -> ProfileStore:
    global _profile_store, _profile_store_backend
    if _profile_store_backend != "memory":
        _profile_store = ProfileStore()
        _profile_store_backend = "memory"
    _profile_store.clear()
    return _profile_store
