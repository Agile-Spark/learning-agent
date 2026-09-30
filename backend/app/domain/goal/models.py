"""Goal domain aggregate helpers."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import UTC, datetime
from typing import TYPE_CHECKING, Any

from app.domain.goal.clarify import ClarifySnapshot
from app.domain.goal.status import GoalPhase, GoalStatus

if TYPE_CHECKING:
    from app.domain.diagnostic.models import DiagnosticSnapshot


def utc_now() -> datetime:
    return datetime.now(UTC)


@dataclass
class GoalEntity:
    """In-memory learning_goal aggregate (02 §5.2)."""

    id: str
    owner_user_id: str
    raw_text: str
    status: GoalStatus
    goal_phase: GoalPhase = GoalPhase.pending_confirmation
    course_version_id: str | None = None
    parsed_fields: dict[str, Any] = field(default_factory=dict)
    plan_json: dict[str, Any] | None = None
    diagnostic_json: dict[str, Any] | None = None
    quota_policy: dict[str, int | str] | None = None
    current_draft_version: int | None = None
    confirmed_version: int | None = None
    classroom_started_at: datetime | None = None
    classroom_thread_id: str | None = None
    lifecycle_status: str = "active"
    fencing_version: int = 0
    deletion_request_id: str | None = None
    deleted_at: datetime | None = None
    created_at: datetime = field(default_factory=utc_now)
    updated_at: datetime = field(default_factory=utc_now)

    def clarify_snapshot(self) -> ClarifySnapshot:
        return ClarifySnapshot.from_parsed_fields(self.parsed_fields)

    def apply_clarify_snapshot(self, snap: ClarifySnapshot) -> None:
        self.parsed_fields = snap.to_parsed_fields()
        self.updated_at = utc_now()

    def apply_diagnostic_snapshot(self, snap: DiagnosticSnapshot) -> None:
        """Persist diagnostic session snapshot."""
        self.diagnostic_json = snap.to_dict()
        self.updated_at = utc_now()

    def apply_plan_json(self, plan: dict[str, Any]) -> None:
        """Persist plan document (T2.3); does not write course_version_id column."""
        self.plan_json = dict(plan)
        self.updated_at = utc_now()
