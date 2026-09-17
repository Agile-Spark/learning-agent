"""Badge projection read API (T7.2)."""

from __future__ import annotations

from typing import Any

from app.core.badges import BadgeStore, get_badge_store
from app.domain.badge.models import BADGE_BY_CODE, BADGE_CATALOG, BadgeAwardRecord


class BadgeService:
    def __init__(self, store: BadgeStore | None = None) -> None:
        self._store_override = store

    @property
    def _store(self) -> BadgeStore:
        return self._store_override if self._store_override is not None else get_badge_store()

    def list_badges_for_user(self, user_id: str) -> dict[str, Any]:
        earned = self._store.list_for_user(user_id)
        earned_codes = {a.badge_code for a in earned}
        catalog: list[dict[str, Any]] = []
        for entry in BADGE_CATALOG:
            catalog.append(
                {
                    **entry.to_dict(),
                    "unlocked": entry.badge_code in earned_codes,
                }
            )
        return {
            "earned": [award_to_response(a) for a in earned],
            "catalog": catalog,
        }


def award_to_response(award: BadgeAwardRecord) -> dict[str, Any]:
    meta = BADGE_BY_CODE.get(award.badge_code)
    return {
        "id": award.id,
        "badge_code": award.badge_code,
        "title": meta.title if meta else award.badge_code,
        "description": meta.description if meta else "",
        "kind": meta.kind if meta else "unknown",
        "earned_at": award.earned_at.isoformat(),
        "goal_id": award.goal_id,
        "stage_id": award.stage_id,
        "course_version_id": award.course_version_id,
        "theme": award.theme,
        "source_event_id": award.source_event_id,
    }


_badge_service: BadgeService | None = None


def get_badge_service() -> BadgeService:
    global _badge_service
    if _badge_service is None:
        _badge_service = BadgeService()
    return _badge_service


def reset_badge_service_for_tests(service: BadgeService | None = None) -> BadgeService:
    global _badge_service
    _badge_service = service if service is not None else BadgeService()
    return _badge_service
