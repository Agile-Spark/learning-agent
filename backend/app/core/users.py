"""In-memory user directory for development sessions (T1.1; Postgres later)."""

from __future__ import annotations

import threading
from dataclasses import dataclass


@dataclass
class UserRecord:
    user_id: str
    display_name: str | None = None
    email: str | None = None


class UserStore:
    """Process-local user upsert map used by dev login and GET /me."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._users: dict[str, UserRecord] = {}

    def upsert(
        self,
        user_id: str,
        *,
        display_name: str | None = None,
        email: str | None = None,
    ) -> UserRecord:
        with self._lock:
            existing = self._users.get(user_id)
            if existing is None:
                record = UserRecord(
                    user_id=user_id,
                    display_name=display_name,
                    email=email,
                )
            else:
                record = UserRecord(
                    user_id=user_id,
                    display_name=(
                        display_name if display_name is not None else existing.display_name
                    ),
                    email=email if email is not None else existing.email,
                )
            self._users[user_id] = record
            return record

    def get(self, user_id: str) -> UserRecord | None:
        with self._lock:
            return self._users.get(user_id)

    def delete(self, user_id: str) -> bool:
        with self._lock:
            return self._users.pop(user_id, None) is not None

    def anonymize(self, user_id: str) -> UserRecord | None:
        """Strip PII while retaining a tombstone row (T8.1)."""
        with self._lock:
            if user_id not in self._users:
                return None
            record = UserRecord(
                user_id=user_id,
                display_name=None,
                email=None,
            )
            self._users[user_id] = record
            return record

    def clear(self) -> None:
        with self._lock:
            self._users.clear()


_user_store = UserStore()


def get_user_store() -> UserStore:
    return _user_store


def reset_user_store_for_tests() -> UserStore:
    _user_store.clear()
    return _user_store
