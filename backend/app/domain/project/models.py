"""Project stage domain models (architecture 02 §5.2 / T7.1)."""

from __future__ import annotations

from dataclasses import dataclass, field, replace
from datetime import UTC, datetime
from typing import Any


def utc_now() -> datetime:
    return datetime.now(UTC)


EVENT_PROJECT_STAGE_COMPLETED = "project_stage.completed"
EVENT_BADGE_AWARDED = "badge.awarded"

STATUS_LOCKED = "locked"
STATUS_AVAILABLE = "available"
STATUS_PASSED = "passed"

PROJECT_NOT_STARTED = "not_started"
PROJECT_IN_PROGRESS = "in_progress"
PROJECT_COMPLETED = "completed"

FORBIDDEN_BADGE_COPY: frozenset[str] = frozenset(
    {
        "已掌握可跳过",
        "技能已掌握",
        "掌握可跳过",
        "系统已自动跳过",
    }
)


@dataclass(frozen=True, slots=True)
class StageTemplate:
    """v0 fixed stage definition (shared structure across C1/C2/C3)."""

    stage_code: str
    order: int
    title: str
    rubric_ref: str
    description: str
    required_checklist: tuple[str, ...]
    min_artifact_refs: int = 1
    min_summary_chars: int = 0


@dataclass(frozen=True, slots=True)
class ProjectTemplate:
    """One completion project per locked course version / theme."""

    theme: str
    course_version_id: str
    title: str
    completion_project: str
    stages: tuple[StageTemplate, ...]


@dataclass(frozen=True, slots=True)
class ProjectStageRecord:
    """Persisted project_stage row (process-local store)."""

    id: str
    goal_id: str
    owner_user_id: str
    stage_code: str
    order: int
    title: str
    rubric_ref: str
    description: str
    status: str
    required_checklist: tuple[str, ...]
    min_artifact_refs: int
    min_summary_chars: int
    artifact_refs: tuple[str, ...] = ()
    checklist: dict[str, bool] = field(default_factory=dict)
    summary: str | None = None
    last_reason_codes: tuple[str, ...] = ()
    submitted_at: datetime | None = None
    completed_at: datetime | None = None

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "goal_id": self.goal_id,
            "owner_user_id": self.owner_user_id,
            "stage_code": self.stage_code,
            "order": self.order,
            "title": self.title,
            "rubric_ref": self.rubric_ref,
            "description": self.description,
            "status": self.status,
            "required_checklist": list(self.required_checklist),
            "min_artifact_refs": self.min_artifact_refs,
            "min_summary_chars": self.min_summary_chars,
            "artifact_refs": list(self.artifact_refs),
            "checklist": dict(self.checklist),
            "summary": self.summary,
            "last_reason_codes": list(self.last_reason_codes),
            "submitted_at": (
                self.submitted_at.isoformat() if self.submitted_at else None
            ),
            "completed_at": (
                self.completed_at.isoformat() if self.completed_at else None
            ),
        }


@dataclass(frozen=True, slots=True)
class GoalProjectRecord:
    """One completion project bound to an active goal."""

    id: str
    goal_id: str
    owner_user_id: str
    course_version_id: str
    theme: str
    title: str
    completion_project: str
    status: str
    stage_ids: tuple[str, ...]
    created_at: datetime
    updated_at: datetime
    completed_at: datetime | None = None

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "goal_id": self.goal_id,
            "owner_user_id": self.owner_user_id,
            "course_version_id": self.course_version_id,
            "theme": self.theme,
            "title": self.title,
            "completion_project": self.completion_project,
            "status": self.status,
            "stage_ids": list(self.stage_ids),
            "created_at": self.created_at.isoformat(),
            "updated_at": self.updated_at.isoformat(),
            "completed_at": (
                self.completed_at.isoformat() if self.completed_at else None
            ),
        }


@dataclass(frozen=True, slots=True)
class ProjectOutboxEvent:
    """In-process outbox event (project_stage.completed / badge.awarded)."""

    id: str
    event_type: str
    payload: dict[str, Any]
    created_at: datetime = field(default_factory=utc_now)
    committed: bool = False
    published: bool = False

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "event_type": self.event_type,
            "payload": dict(self.payload),
            "created_at": self.created_at.isoformat(),
            "committed": self.committed,
            "published": self.published,
        }


@dataclass(frozen=True, slots=True)
class StageAcceptanceResult:
    """Deterministic acceptance outcome (+ optional Fake Judge placeholder)."""

    passed: bool
    reason_codes: tuple[str, ...]
    fake_judge_used: bool = False
    fake_judge_passed: bool | None = None

    def to_dict(self) -> dict[str, Any]:
        return {
            "passed": self.passed,
            "reason_codes": list(self.reason_codes),
            "fake_judge_used": self.fake_judge_used,
            "fake_judge_passed": self.fake_judge_passed,
        }


def copy_stage(stage: ProjectStageRecord, **updates: Any) -> ProjectStageRecord:
    return replace(stage, **updates)


def copy_project(project: GoalProjectRecord, **updates: Any) -> GoalProjectRecord:
    return replace(project, **updates)
