"""Explicit manual reconciliation for historical Goal migration fences."""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.adapters.db.goal_migration import _source_hash
from app.adapters.db.models import (
    ClassroomThreadRow,
    GoalConversationStateRow,
    GoalConversationTurnRow,
    GoalMigrationCheckpointRow,
    GoalMigrationIssueRow,
    LearningGoal,
)
from app.core.config import get_settings
from app.domain.goal.topic import assess_topic

CALCULATION_VERSION = "mvp59-reconciliation-v1"
REQUIRED_COUNTS = frozenset({"clarification_count", "adjustment_count", "topic_completion_count"})
HARD_BLOCKING_ISSUES = frozenset(
    {
        "CLASSROOM_OWNER_MISMATCH",
        "CLASSROOM_BINDING_MISMATCH",
        "LEGACY_VERSION_MUTATED",
        "LEGACY_VERSION_MISMATCH",
        "COURSE_VERSION_MISMATCH",
        "CLASSROOM_VERSION_MISMATCH",
        "LEGACY_PLAN_INVALID",
        "LEGACY_OUTLINE_MISSING",
        "LEGACY_NODES_INVALID",
    }
)


@dataclass(frozen=True)
class ReconciliationResult:
    goal_id: str
    status: str
    issue_codes: tuple[str, ...]


def reconcile_goal(
    session: Session,
    *,
    goal_id: str,
    owner_user_id: str,
    auditor: str,
    basis: str,
    counts: dict[str, int],
    topic: dict[str, Any] | None = None,
    expected_source_hash: str | None = None,
    reviewed_issues: dict[str, str] | None = None,
) -> ReconciliationResult:
    """Atomically release one reviewed goal after explicit human evidence."""
    if not auditor.strip() or not basis.strip() or not expected_source_hash:
        raise ValueError("auditor and basis are required")
    if set(counts) != REQUIRED_COUNTS:
        raise ValueError("counts must contain exactly the three historical counters")
    if any(
        isinstance(value, bool) or not isinstance(value, int) or value < 0
        for value in counts.values()
    ):
        raise ValueError("counts must be non-negative integers")
    goal = session.scalar(select(LearningGoal).where(LearningGoal.id == goal_id).with_for_update())
    if goal is None or goal.owner_user_id != owner_user_id:
        raise ValueError("goal owner mismatch")
    prior = session.get(GoalMigrationIssueRow, (goal_id, "RECONCILED"))
    if goal.migration_status == "ready":
        if (
            prior is not None
            and prior.owner_user_id == owner_user_id
            and prior.details.get("source_hash") == expected_source_hash
        ):
            return ReconciliationResult(goal_id=goal_id, status="already_applied", issue_codes=())
        return ReconciliationResult(
            goal_id=goal_id, status="blocked", issue_codes=("RECONCILIATION_REPLAY_CONFLICT",)
        )
    checkpoint = session.get(GoalMigrationCheckpointRow, goal_id)
    thread = session.scalar(select(ClassroomThreadRow).where(ClassroomThreadRow.goal_id == goal_id))
    if checkpoint is None or checkpoint.owner_user_id != owner_user_id:
        return _blocked(session, goal, "RECONCILIATION_CHECKPOINT_MISSING")
    if (
        checkpoint.calculation_version != "mvp59-source-v1"
        or (expected_source_hash is not None and expected_source_hash != checkpoint.source_hash)
        or checkpoint.source_hash != _source_hash(session, goal, thread)
    ):
        return _blocked(session, goal, "BACKFILL_SOURCE_CHANGED")
    open_issues = session.scalars(
        select(GoalMigrationIssueRow).where(
            GoalMigrationIssueRow.goal_id == goal_id, GoalMigrationIssueRow.disposition == "open"
        )
    ).all()
    reviewed = reviewed_issues or {}
    blocking = [
        i
        for i in open_issues
        if i.code in HARD_BLOCKING_ISSUES or not str(reviewed.get(i.code) or "").strip()
    ]
    if blocking:
        return _blocked(session, goal, "MANUAL_RECONCILIATION_REQUIRED")
    if not _verified_topic(session, goal, topic):
        return _blocked(session, goal, "TOPIC_EVIDENCE_REQUIRED")
    now = datetime.now(UTC)
    policy = dict(get_settings().goal_quota_policy_snapshot)
    goal.quota_policy = policy
    state = session.get(GoalConversationStateRow, goal_id)
    if state is None:
        state = GoalConversationStateRow(goal_id=goal_id, owner_user_id=owner_user_id)
        session.add(state)
    state.owner_user_id = owner_user_id
    state.clarification_count = int(counts["clarification_count"])
    state.adjustment_count = int(counts["adjustment_count"])
    state.topic_completion_count = int(counts["topic_completion_count"])
    if topic:
        state.topic_assessment = str(topic.get("assessment") or "unknown")
        state.topic_name = topic.get("name")
        state.topic_source_snippet = topic.get("source_snippet")
        state.topic_source_turn_id = topic.get("source_turn_id")
        state.topic_extractor_version = topic.get("extractor_version")
    goal.migration_status = "ready"
    goal.updated_at = now
    for issue in open_issues:
        issue.disposition = "resolved"
        issue.details = {
            **(issue.details or {}),
            "auditor": auditor,
            "basis": basis,
            "resolved_at": now.isoformat(),
            "calculation_version": CALCULATION_VERSION,
            "issue_basis": reviewed.get(issue.code),
        }
    audit = {
        "auditor": auditor,
        "basis": basis,
        "counts": counts,
        "source_hash": checkpoint.source_hash,
        "policy_fingerprint": hashlib.sha256(
            json.dumps(policy, sort_keys=True).encode()
        ).hexdigest(),
        "topic": topic,
        "calculation_version": CALCULATION_VERSION,
    }
    existing_audit = session.get(GoalMigrationIssueRow, (goal_id, "RECONCILED"))
    if existing_audit is None:
        session.add(
            GoalMigrationIssueRow(
                goal_id=goal_id,
                code="RECONCILED",
                owner_user_id=owner_user_id,
                disposition="resolved",
                details=audit,
            )
        )
    session.flush()
    return ReconciliationResult(
        goal_id=goal_id, status="ready", issue_codes=tuple(i.code for i in open_issues)
    )


def _blocked(session: Session, goal: LearningGoal, code: str) -> ReconciliationResult:
    issue = session.get(GoalMigrationIssueRow, (goal.id, code))
    if issue is None:
        session.add(
            GoalMigrationIssueRow(
                goal_id=goal.id, code=code, owner_user_id=goal.owner_user_id, disposition="open"
            )
        )
    return ReconciliationResult(goal_id=goal.id, status="blocked", issue_codes=(code,))


def _verified_topic(session: Session, goal: LearningGoal, topic: dict[str, Any] | None) -> bool:
    if not isinstance(topic, dict) or topic.get("assessment") not in {"known", "absent"}:
        return False
    sources = {"raw_text": goal.raw_text}
    for turn in session.scalars(
        select(GoalConversationTurnRow).where(
            GoalConversationTurnRow.goal_id == goal.id,
            GoalConversationTurnRow.owner_user_id == goal.owner_user_id,
            GoalConversationTurnRow.role == "user",
        )
    ):
        sources[turn.turn_id] = turn.content
    if topic["assessment"] == "absent":
        digest = hashlib.sha256(
            json.dumps(sources, sort_keys=True, ensure_ascii=False).encode()
        ).hexdigest()
        return (
            topic.get("sources_hash") == digest
            and bool(str(topic.get("basis") or "").strip())
            and all(assess_topic(value) is None for value in sources.values())
        )
    source = sources.get(str(topic.get("source_turn_id")))
    snippet = str(topic.get("source_snippet") or "").strip()
    if source is None or not snippet or snippet not in source:
        return False
    candidate = assess_topic(snippet)
    return (
        candidate is not None
        and candidate.name == topic.get("name")
        and candidate.extractor_version == topic.get("extractor_version")
    )
