"""Mastery projection models (T5.3 authoritative track · frozen weights).

``algorithm_state=frozen`` per 北辰-T5.3 §3. Authority ``mastered`` is granted
only by three-layer AND (``layers_met``); ``score`` / ``W_eff`` are display-only.
``skip_allowed`` remains forever false unless a separate product change lands.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import UTC, datetime
from typing import Any

from app.domain.assessment.models import (
    ALGORITHM_VERSION_PROVISIONAL,
    EVIDENCE_STATUS_PROVISIONAL,
    LAYER_CAN_DO,
    LAYER_CAN_EXPLAIN,
    LAYER_CAN_TRANSFER,
)

# Re-export algorithm id — frozen table still uses evidence_weight_v0.
ALGORITHM_VERSION = ALGORITHM_VERSION_PROVISIONAL  # evidence_weight_v0
ALGORITHM_STATE = "frozen"

STATUS_PROVISIONAL = EVIDENCE_STATUS_PROVISIONAL
STATUS_NOT_STARTED = "not_started"
STATUS_IN_PROGRESS = "in_progress"
STATUS_NEEDS_REVIEW = "needs_review"
STATUS_MASTERED = "mastered"

# 北辰决议 §5 / T5.3 §5 — user-visible labels (never 「已掌握可跳过」).
DISPLAY_NOT_STARTED = "未开始"
DISPLAY_IN_PROGRESS = "学习中"
DISPLAY_PROVISIONAL = "进展中（待巩固）"
DISPLAY_NEEDS_REVIEW = "待补强"
DISPLAY_MASTERED = "已达标（可复习）"
ADVISORY_PROVISIONAL = "进度基于练习与评测证据，完整标准校准前仅供参考。"

FORBIDDEN_COPY_PHRASES = frozenset(
    {
        "已掌握可跳过",
        "已学会可跳过",
        "已自动跳过",
        "系统已自动跳过",
        "掌握概率",
    }
)

EVENT_MASTERY_PROJECTION_UPDATED = "mastery.projection_updated"

# --- Frozen constants (北辰-T5.3 §3 · algorithm_state=frozen) ---
T_E: float = 0.7  # confidence >= T_E
W_DO: float = 1.0
W_EXPLAIN: float = 1.0
W_TRANSFER: float = 1.0
D_REPEAT: float = 0.5
D_HINT: float = 0.7
D_STALE_VERSION: float = 0.0  # evidence void for layer pass
SKIP_MASTERED: bool = False  # product OFF — never enable path skip

LAYER_WEIGHTS: dict[str, float] = {
    LAYER_CAN_DO: W_DO,
    LAYER_CAN_EXPLAIN: W_EXPLAIN,
    LAYER_CAN_TRANSFER: W_TRANSFER,
}

ASSESSMENT_LAYERS = (LAYER_CAN_DO, LAYER_CAN_EXPLAIN, LAYER_CAN_TRANSFER)


def utc_now() -> datetime:
    return datetime.now(UTC)


@dataclass(frozen=True, slots=True)
class MasteryEvidence:
    """Append-only mastery_evidence row (02 §5.2) — never rewritten in place."""

    id: str
    user_id: str
    node_id: str
    layer: str
    refs: tuple[str, ...] = ()
    weight: float = 0.0
    algorithm_version: str = ALGORITHM_VERSION
    status: str = STATUS_PROVISIONAL
    source_candidate_id: str | None = None
    confidence: float | None = None
    reason_codes: tuple[str, ...] = ()
    goal_id: str | None = None
    thread_id: str | None = None
    practice_run_id: str | None = None
    # Derate / replay metadata (灵枢 §10.2 conditions 2–4).
    item_id: str | None = None
    course_version: str | None = None
    locked_course_version: str | None = None
    help_pending_retest: bool = False
    created_at: datetime = field(default_factory=utc_now)

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "user_id": self.user_id,
            "node_id": self.node_id,
            "layer": self.layer,
            "refs": list(self.refs),
            "weight": self.weight,
            "algorithm_version": self.algorithm_version,
            "status": self.status,
            "source_candidate_id": self.source_candidate_id,
            "confidence": self.confidence,
            "reason_codes": list(self.reason_codes),
            "goal_id": self.goal_id,
            "thread_id": self.thread_id,
            "practice_run_id": self.practice_run_id,
            "item_id": self.item_id,
            "course_version": self.course_version,
            "locked_course_version": self.locked_course_version,
            "help_pending_retest": self.help_pending_retest,
            "created_at": self.created_at.isoformat(),
        }


@dataclass(frozen=True, slots=True)
class NodeMasteryProjection:
    """node_mastery projection — authoritative when frozen + three layers AND."""

    user_id: str
    node_id: str
    dimensions: dict[str, bool]
    score: float
    goal_id: str | None = None
    algorithm_version: str = ALGORITHM_VERSION
    algorithm_state: str = ALGORITHM_STATE
    version: int = 1
    status: str = STATUS_PROVISIONAL
    display_status: str = DISPLAY_PROVISIONAL
    mastered: bool = False
    skip_allowed: bool = False
    layers_met: tuple[str, ...] = ()
    evidence_ids: tuple[str, ...] = ()
    layer_weights_eff: dict[str, float] = field(default_factory=dict)
    updated_at: datetime = field(default_factory=utc_now)

    def __post_init__(self) -> None:
        if self.skip_allowed:
            raise ValueError("skip_allowed must remain False (skip_mastered=OFF)")
        if self.mastered and self.status != STATUS_MASTERED:
            raise ValueError("mastered=True requires status=mastered")
        if self.status == STATUS_MASTERED and not self.mastered:
            raise ValueError("status=mastered requires mastered=True")
        if self.mastered and self.display_status != DISPLAY_MASTERED:
            raise ValueError(
                f"mastered display must be {DISPLAY_MASTERED!r}, "
                f"got {self.display_status!r}"
            )

    def to_dict(self) -> dict[str, Any]:
        return {
            "user_id": self.user_id,
            "node_id": self.node_id,
            "goal_id": self.goal_id,
            "dimensions": dict(self.dimensions),
            "score": self.score,
            "algorithm_version": self.algorithm_version,
            "algorithm_state": self.algorithm_state,
            "version": self.version,
            "status": self.status,
            "display_status": self.display_status,
            "mastered": self.mastered,
            "skip_allowed": False,
            "layers_met": list(self.layers_met),
            "evidence_ids": list(self.evidence_ids),
            "layer_weights_eff": dict(self.layer_weights_eff),
            "updated_at": self.updated_at.isoformat(),
            "advisory": ADVISORY_PROVISIONAL,
        }


@dataclass(frozen=True, slots=True)
class ReviewItemPlaceholder:
    """review_item stub — may mark ready for review; never drives skip."""

    id: str
    user_id: str
    node_id: str
    goal_id: str | None = None
    due_at: datetime | None = None
    interval_days: int | None = None
    status: str = "placeholder"
    enqueued: bool = False
    created_at: datetime = field(default_factory=utc_now)

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "user_id": self.user_id,
            "node_id": self.node_id,
            "goal_id": self.goal_id,
            "due_at": self.due_at.isoformat() if self.due_at else None,
            "interval_days": self.interval_days,
            "status": self.status,
            "enqueued": False,
            "created_at": self.created_at.isoformat(),
        }


@dataclass(frozen=True, slots=True)
class MasteryOutboxEvent:
    """Process-local outbox row (ADR-008: commit then publish)."""

    id: str
    event_type: str
    user_id: str
    node_id: str
    payload: dict[str, Any]
    goal_id: str | None = None
    committed: bool = False
    published: bool = False
    created_at: datetime = field(default_factory=utc_now)

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "event_type": self.event_type,
            "user_id": self.user_id,
            "node_id": self.node_id,
            "payload": dict(self.payload),
            "committed": self.committed,
            "published": self.published,
            "created_at": self.created_at.isoformat(),
        }
