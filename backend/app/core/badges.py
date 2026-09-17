"""In-memory badge_award projection store (T7.2)."""

from __future__ import annotations

import threading
from dataclasses import replace

from app.domain.badge.models import BadgeAwardRecord


class BadgeStore:
    """Process-local badge awards; unique on (user_id, badge_code)."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._by_id: dict[str, BadgeAwardRecord] = {}
        self._by_user_code: dict[tuple[str, str], str] = {}

    def get(self, award_id: str) -> BadgeAwardRecord | None:
        with self._lock:
            item = self._by_id.get(award_id)
            return replace(item) if item is not None else None

    def get_by_user_code(
        self, user_id: str, badge_code: str
    ) -> BadgeAwardRecord | None:
        with self._lock:
            aid = self._by_user_code.get((user_id, badge_code))
            if aid is None:
                return None
            item = self._by_id.get(aid)
            return replace(item) if item is not None else None

    def put_if_absent(self, award: BadgeAwardRecord) -> tuple[BadgeAwardRecord, bool]:
        """Insert award; returns (record, created). Idempotent on user+code."""
        with self._lock:
            key = (award.user_id, award.badge_code)
            existing_id = self._by_user_code.get(key)
            if existing_id is not None:
                existing = self._by_id[existing_id]
                return replace(existing), False
            stored = replace(award)
            self._by_id[award.id] = stored
            self._by_user_code[key] = award.id
            return replace(stored), True

    def list_for_user(self, user_id: str) -> list[BadgeAwardRecord]:
        with self._lock:
            items = [
                replace(a)
                for a in self._by_id.values()
                if a.user_id == user_id
            ]
        items.sort(key=lambda a: a.earned_at, reverse=True)
        return items

    def delete_for_user(self, user_id: str) -> int:
        with self._lock:
            award_ids = [
                aid
                for aid, a in self._by_id.items()
                if a.user_id == user_id
            ]
            for aid in award_ids:
                del self._by_id[aid]
            code_keys = [k for k in self._by_user_code if k[0] == user_id]
            for k in code_keys:
                del self._by_user_code[k]
            return len(award_ids)

    def clear(self) -> None:
        with self._lock:
            self._by_id.clear()
            self._by_user_code.clear()


_badge_store = BadgeStore()


def get_badge_store() -> BadgeStore:
    return _badge_store


def reset_badge_store_for_tests(store: BadgeStore | None = None) -> BadgeStore:
    global _badge_store
    if store is not None:
        _badge_store = store
    else:
        _badge_store.clear()
    return _badge_store
