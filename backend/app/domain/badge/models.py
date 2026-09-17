"""Badge catalog + award models (T7.2; 北辰 §5 stage/course completion semantics)."""

from __future__ import annotations

from dataclasses import dataclass, replace
from datetime import UTC, datetime
from typing import Any

from app.domain.project.models import FORBIDDEN_BADGE_COPY
from app.domain.project.templates import STAGE_ACCEPTANCE, STAGE_DRAFT

KIND_STAGE_COMPLETED = "stage_completed"
KIND_COURSE_COMPLETED = "course_completed"

# Stable badge codes — never imply mastery/skip.
BADGE_STAGE_DRAFT = "badge_stage_draft_delivery"
BADGE_STAGE_ACCEPTANCE = "badge_stage_acceptance"
BADGE_COURSE_C1 = "badge_course_c1_completed"
BADGE_COURSE_C2 = "badge_course_c2_completed"
BADGE_COURSE_C3 = "badge_course_c3_completed"

EVENT_BADGE_AWARDED = "badge.awarded"


def utc_now() -> datetime:
    return datetime.now(UTC)


@dataclass(frozen=True, slots=True)
class BadgeCatalogEntry:
    """Display catalog row (earned + pending unlock)."""

    badge_code: str
    title: str
    description: str
    kind: str
    unlock_hint: str

    def to_dict(self) -> dict[str, Any]:
        return {
            "badge_code": self.badge_code,
            "title": self.title,
            "description": self.description,
            "kind": self.kind,
            "unlock_hint": self.unlock_hint,
        }


@dataclass(frozen=True, slots=True)
class BadgeAwardRecord:
    """badge_award projection row."""

    id: str
    user_id: str
    badge_code: str
    earned_at: datetime
    source_event_id: str
    goal_id: str | None = None
    stage_id: str | None = None
    course_version_id: str | None = None
    theme: str | None = None

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "user_id": self.user_id,
            "badge_code": self.badge_code,
            "earned_at": self.earned_at.isoformat(),
            "source_event_id": self.source_event_id,
            "goal_id": self.goal_id,
            "stage_id": self.stage_id,
            "course_version_id": self.course_version_id,
            "theme": self.theme,
        }


BADGE_CATALOG: tuple[BadgeCatalogEntry, ...] = (
    BadgeCatalogEntry(
        badge_code=BADGE_STAGE_DRAFT,
        title="阶段完成：草稿交付",
        description="完成完成项目的「草稿交付」阶段（产物引用 + 自检）。",
        kind=KIND_STAGE_COMPLETED,
        unlock_hint="在已确认计划的目标项目中通过草稿交付阶段。",
    ),
    BadgeCatalogEntry(
        badge_code=BADGE_STAGE_ACCEPTANCE,
        title="阶段完成：验收通过",
        description="完成完成项目的「验收通过」阶段。",
        kind=KIND_STAGE_COMPLETED,
        unlock_hint="在草稿交付之后通过项目验收阶段。",
    ),
    BadgeCatalogEntry(
        badge_code=BADGE_COURSE_C1,
        title="课程完成：C1 LLM 入门",
        description="完成 C1 完成项目全部阶段（课程完成，非技能掌握跳过）。",
        kind=KIND_COURSE_COMPLETED,
        unlock_hint="锁定 C1 课纲的目标项目全部阶段通过。",
    ),
    BadgeCatalogEntry(
        badge_code=BADGE_COURSE_C2,
        title="课程完成：C2 RAG",
        description="完成 C2 完成项目全部阶段（课程完成，非技能掌握跳过）。",
        kind=KIND_COURSE_COMPLETED,
        unlock_hint="锁定 C2 课纲的目标项目全部阶段通过。",
    ),
    BadgeCatalogEntry(
        badge_code=BADGE_COURSE_C3,
        title="课程完成：C3 Agent",
        description="完成 C3 完成项目全部阶段（课程完成，非技能掌握跳过）。",
        kind=KIND_COURSE_COMPLETED,
        unlock_hint="锁定 C3 课纲的目标项目全部阶段通过。",
    ),
)

BADGE_BY_CODE: dict[str, BadgeCatalogEntry] = {b.badge_code: b for b in BADGE_CATALOG}

STAGE_CODE_TO_BADGE: dict[str, str] = {
    STAGE_DRAFT: BADGE_STAGE_DRAFT,
    STAGE_ACCEPTANCE: BADGE_STAGE_ACCEPTANCE,
}

THEME_TO_COURSE_BADGE: dict[str, str] = {
    "C1": BADGE_COURSE_C1,
    "C2": BADGE_COURSE_C2,
    "C3": BADGE_COURSE_C3,
}


def assert_badge_catalog_copy_safe() -> None:
    """Reject forbidden mastery/skip wording in catalog (北辰 §5)."""
    for entry in BADGE_CATALOG:
        blob = f"{entry.title}\n{entry.description}\n{entry.unlock_hint}"
        for forbidden in FORBIDDEN_BADGE_COPY:
            if forbidden in blob:
                raise AssertionError(
                    f"forbidden badge copy {forbidden!r} in {entry.badge_code}"
                )


assert_badge_catalog_copy_safe()


def copy_award(award: BadgeAwardRecord, **updates: Any) -> BadgeAwardRecord:
    return replace(award, **updates)
