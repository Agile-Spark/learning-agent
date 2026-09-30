"""Conservative, repeatable backfill of legacy goal outline references."""

from __future__ import annotations

import json
from collections.abc import Sequence
from copy import deepcopy
from dataclasses import dataclass
from datetime import UTC, datetime
from hashlib import sha256
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.adapters.db.models import (
    ClassroomThreadRow,
    GoalMigrationCheckpointRow,
    GoalMigrationIssueRow,
    GoalSyllabusNodeRow,
    GoalSyllabusVersionRow,
    IdempotencyRecordRow,
    LearningGoal,
)
from app.domain.goal.status import GoalPhase

LEGACY_QUOTA_SOURCE_ROUTES = (
    "POST /goals",
    "POST /goals/{goal_id}/clarify",
    "POST /goals/{goal_id}/diagnostic/answers",
    "POST /goals/{goal_id}/plan/refine",
    "POST /goals/{goal_id}/plan/abandon",
    "POST /goals/{goal_id}/plan/retry",
)


@dataclass(frozen=True)
class BackfillBatch:
    processed: int
    next_goal_id: str | None


def backfill_legacy_goal_batch(
    session: Session, *, after_goal_id: str | None = None, limit: int = 100
) -> BackfillBatch:
    if limit < 1:
        raise ValueError("limit must be positive")
    query = select(LearningGoal).where(LearningGoal.migration_status == "review_required")
    if after_goal_id is not None:
        query = query.where(LearningGoal.id > after_goal_id)
    goals = session.scalars(query.order_by(LearningGoal.id).limit(limit).with_for_update()).all()
    for goal in goals:
        _backfill_goal(session, goal)
        session.flush()
        thread = session.scalar(
            select(ClassroomThreadRow).where(ClassroomThreadRow.goal_id == goal.id)
        )
        _save_checkpoint(session, goal, thread)
    return BackfillBatch(processed=len(goals), next_goal_id=goals[-1].id if goals else None)


def _backfill_goal(session: Session, goal: LearningGoal) -> None:
    _record_issue(session, goal, "HISTORICAL_GOAL_NOT_RECONCILED")
    _record_legacy_quota_sources(session, goal)
    thread = session.scalar(select(ClassroomThreadRow).where(ClassroomThreadRow.goal_id == goal.id))
    has_owned_thread = thread is not None and thread.owner_user_id == goal.owner_user_id
    if thread is not None and not has_owned_thread:
        _record_issue(session, goal, "CLASSROOM_OWNER_MISMATCH")
    if has_owned_thread and thread is not None:
        if goal.classroom_thread_id not in {None, thread.id}:
            _record_issue(session, goal, "CLASSROOM_BINDING_MISMATCH")
        else:
            goal.classroom_thread_id = thread.id
            goal.classroom_started_at = goal.classroom_started_at or thread.created_at
    if goal.status == "archived":
        goal.goal_phase = GoalPhase.archived.value
    elif goal.status == "completed":
        goal.goal_phase = GoalPhase.completed.value
    elif goal.status == "paused":
        goal.goal_phase = GoalPhase.studying.value
        if not has_owned_thread:
            _record_issue(session, goal, "PAUSED_WITHOUT_CLASSROOM_THREAD")
    elif goal.status == "active":
        goal.goal_phase = (
            GoalPhase.studying.value if has_owned_thread else GoalPhase.confirmed.value
        )
    else:
        goal.goal_phase = GoalPhase.pending_confirmation.value

    plan = goal.plan_json
    if plan is None:
        if goal.status in {"active", "paused", "completed", "archived"}:
            _record_issue(session, goal, "LEGACY_OUTLINE_MISSING")
        return
    if not isinstance(plan, dict):
        _record_issue(session, goal, "LEGACY_PLAN_INVALID")
        return
    draft = plan.get("draft")
    if not isinstance(draft, dict):
        if goal.status in {"active", "paused", "completed", "archived"}:
            _record_issue(session, goal, "LEGACY_OUTLINE_MISSING")
        return
    version = _positive_int(plan.get("plan_version"))
    if version is None:
        _record_issue(session, goal, "LEGACY_VERSION_MISSING")
        return
    draft_version = draft.get("version")
    if draft_version is not None and _positive_int(draft_version) != version:
        _record_issue(session, goal, "LEGACY_VERSION_MISMATCH")
        return
    payload = deepcopy(draft)
    payload["version"] = version
    payload["legacy_schema"] = True
    existing = session.get(GoalSyllabusVersionRow, (goal.id, version))
    if existing is None:
        session.add(
            GoalSyllabusVersionRow(
                goal_id=goal.id,
                version=version,
                owner_user_id=goal.owner_user_id,
                payload=payload,
            )
        )
        session.flush()
    elif existing.owner_user_id != goal.owner_user_id or existing.payload != payload:
        _record_issue(session, goal, "LEGACY_VERSION_MUTATED")
        return
    goal.current_draft_version = version
    nodes_valid = _backfill_nodes(session, goal, version, draft.get("nodes"))
    if goal.status in {"active", "paused", "completed", "archived"}:
        course_version = goal.course_version_id
        if nodes_valid and course_version == f"personal:{goal.id}:{version}":
            goal.confirmed_version = version
        else:
            _record_issue(session, goal, "COURSE_VERSION_MISMATCH")
    if thread is not None and thread.course_version_id != goal.course_version_id:
        _record_issue(session, goal, "CLASSROOM_VERSION_MISMATCH")


def stale_legacy_goal_ids(session: Session) -> list[str]:
    stale: list[str] = []
    goals = session.scalars(
        select(LearningGoal)
        .where(LearningGoal.migration_status == "review_required")
        .order_by(LearningGoal.id)
    )
    for goal in goals:
        checkpoint = session.get(GoalMigrationCheckpointRow, goal.id)
        thread = session.scalar(
            select(ClassroomThreadRow).where(ClassroomThreadRow.goal_id == goal.id)
        )
        if (
            checkpoint is None
            or checkpoint.owner_user_id != goal.owner_user_id
            or checkpoint.calculation_version != "mvp59-source-v1"
            or checkpoint.source_hash != _source_hash(session, goal, thread)
        ):
            stale.append(goal.id)
    return stale


def _save_checkpoint(
    session: Session, goal: LearningGoal, thread: ClassroomThreadRow | None
) -> None:
    checkpoint = session.get(GoalMigrationCheckpointRow, goal.id)
    source_hash = _source_hash(session, goal, thread)
    if checkpoint is None:
        checkpoint = GoalMigrationCheckpointRow(goal_id=goal.id)
        session.add(checkpoint)
    checkpoint.owner_user_id = goal.owner_user_id
    checkpoint.source_hash = source_hash
    checkpoint.calculation_version = "mvp59-source-v1"
    checkpoint.checked_at = datetime.now(UTC)


def _source_hash(session: Session, goal: LearningGoal, thread: ClassroomThreadRow | None) -> str:
    records = session.scalars(
        select(IdempotencyRecordRow).where(
            IdempotencyRecordRow.owner_user_id == goal.owner_user_id,
            IdempotencyRecordRow.resource_id == goal.id,
            IdempotencyRecordRow.route.in_(LEGACY_QUOTA_SOURCE_ROUTES),
        )
    )
    source_ids = sorted(
        (
            record.operation,
            record.key,
            record.route,
            record.request_hash,
            record.response_status,
            record.created_at.isoformat(),
        )
        for record in records
    )
    payload = {
        "goal_id": goal.id,
        "owner_user_id": goal.owner_user_id,
        "raw_text": goal.raw_text,
        "status": goal.status,
        "course_version_id": goal.course_version_id,
        "plan_json": goal.plan_json,
        "diagnostic_json": goal.diagnostic_json,
        "updated_at": goal.updated_at.isoformat(),
        "thread_owner_user_id": thread.owner_user_id if thread else None,
        "thread_id": thread.id if thread else None,
        "thread_course_version_id": thread.course_version_id if thread else None,
        "thread_created_at": thread.created_at.isoformat() if thread else None,
        "source_ids": source_ids,
    }
    return sha256(
        json.dumps(payload, sort_keys=True, ensure_ascii=False, default=str).encode("utf-8")
    ).hexdigest()


def _backfill_nodes(session: Session, goal: LearningGoal, version: int, raw_nodes: Any) -> bool:
    nodes = _legacy_nodes(raw_nodes)
    if nodes is None:
        _record_issue(session, goal, "LEGACY_NODES_INVALID")
        return False
    valid = True
    for node_id, order in nodes:
        existing = session.get(GoalSyllabusNodeRow, (goal.id, version, node_id))
        if existing is None:
            session.add(
                GoalSyllabusNodeRow(
                    goal_id=goal.id,
                    version=version,
                    node_id=node_id,
                    owner_user_id=goal.owner_user_id,
                    node_order=order,
                )
            )
        elif existing.owner_user_id != goal.owner_user_id or existing.node_order != order:
            _record_issue(session, goal, "LEGACY_NODE_MUTATED")
            valid = False
    return valid


def _legacy_nodes(raw_nodes: Any) -> Sequence[tuple[str, int]] | None:
    if not isinstance(raw_nodes, list) or not raw_nodes:
        return None
    result: list[tuple[str, int]] = []
    for index, raw_node in enumerate(raw_nodes, start=1):
        if not isinstance(raw_node, dict):
            return None
        node_id = raw_node.get("node_id")
        if not isinstance(node_id, str) or not node_id.strip():
            return None
        order = _positive_int(raw_node.get("order"))
        if order != index:
            return None
        result.append((node_id, order))
    if len({node_id for node_id, _ in result}) != len(result):
        return None
    return result


def _positive_int(value: Any) -> int | None:
    return value if isinstance(value, int) and not isinstance(value, bool) and value > 0 else None


def _record_issue(session: Session, goal: LearningGoal, code: str) -> None:
    if session.get(GoalMigrationIssueRow, (goal.id, code)) is None:
        session.add(
            GoalMigrationIssueRow(
                goal_id=goal.id,
                code=code,
                owner_user_id=goal.owner_user_id,
                disposition="open",
            )
        )


def _record_legacy_quota_sources(session: Session, goal: LearningGoal) -> None:
    if goal.status in {
        "active",
        "paused",
        "completed",
        "archived",
    }:
        return
    diagnostic = goal.diagnostic_json
    plan = goal.plan_json
    counted = diagnostic.get("counted_answers") if isinstance(diagnostic, dict) else None
    optimized = plan.get("optimize_rounds") if isinstance(plan, dict) else None
    records = session.scalars(
        select(IdempotencyRecordRow).where(
            IdempotencyRecordRow.owner_user_id == goal.owner_user_id,
            IdempotencyRecordRow.resource_id == goal.id,
            IdempotencyRecordRow.response_status.in_((200, 201)),
            IdempotencyRecordRow.route.in_(LEGACY_QUOTA_SOURCE_ROUTES),
        )
    ).all()
    source_ids = sorted(
        sha256(
            f"{record.operation}:{record.key}:{record.route}:{record.request_hash}".encode()
        ).hexdigest()
        for record in records
    )
    opening_count = sum(record.route == "POST /goals" for record in records)
    clarify_count = sum(record.route.endswith("/clarify") for record in records)
    answer_count = sum(record.route.endswith("/diagnostic/answers") for record in records)
    adjustment_count = sum(record.route.endswith("/plan/refine") for record in records)
    abandon_count = sum(record.route.endswith("/plan/abandon") for record in records)
    retry_count = sum(record.route.endswith("/plan/retry") for record in records)
    regeneration_count = abandon_count + retry_count
    counted_answers = _positive_int(counted)
    expected_answers = counted_answers - 1 if counted_answers is not None else None
    expected_adjustments = optimized if isinstance(optimized, int) and optimized >= 0 else None
    count_sources_consistent = (
        opening_count == 1
        and counted_answers == opening_count + answer_count
        and expected_adjustments is not None
        and expected_adjustments <= adjustment_count
        and regeneration_count == 0
    )
    issue = session.get(GoalMigrationIssueRow, (goal.id, "QUOTA_RECONCILIATION_REQUIRED"))
    if issue is None:
        issue = GoalMigrationIssueRow(
            goal_id=goal.id,
            code="QUOTA_RECONCILIATION_REQUIRED",
            owner_user_id=goal.owner_user_id,
            disposition="open",
        )
        session.add(issue)
    issue.details = {
        "calculation_version": "mvp59-evidence-v1",
        "legacy_counted_answers": counted,
        "legacy_optimize_rounds": optimized,
        "source_ids": source_ids,
        "opening_source_count": opening_count,
        "clarify_source_count": clarify_count,
        "answer_source_count": answer_count,
        "adjustment_source_count": adjustment_count,
        "abandon_source_count": abandon_count,
        "retry_source_count": retry_count,
        "regeneration_source_count": regeneration_count,
        "candidate_clarification_count": opening_count + clarify_count + answer_count,
        "candidate_adjustment_count": adjustment_count + abandon_count,
        "count_sources_consistent": count_sources_consistent,
        "diagnostic_count_difference": (
            counted_answers - opening_count - answer_count
            if counted_answers is not None
            else None
        ),
        "answer_count_difference": (
            expected_answers - answer_count if expected_answers is not None else None
        ),
        "adjustment_count_difference": (
            expected_adjustments - adjustment_count if expected_adjustments is not None else None
        ),
        "status": "requires_manual_reconciliation",
    }
