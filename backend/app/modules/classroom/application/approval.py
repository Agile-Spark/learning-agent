"""Fixed snapshot approval ledger. Dispatch is deliberately absent."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime, timedelta
from typing import cast

from app.core.errors import AppError
from app.modules.classroom.application.deletion_barrier import assert_v2_writes_allowed
from app.modules.classroom.contracts import (
    ApprovalDecisionCommand,
    ApprovalStatus,
    ApprovalView,
)
from app.modules.classroom.ports import (
    ActionRecord,
    ApprovalRecord,
    ClassroomV2UnitOfWork,
    JournalEventRecord,
)
from app.modules.practice.ports import PracticeSnapshotPort
from app.modules.practice.public import classroom_execution_policy
from app.runtime.execution.lease import LeaseClaim


def _view(approval: ApprovalRecord) -> ApprovalView:
    status = approval.status
    if status == "pending" and approval.expires_at <= datetime.now(UTC):
        status = "expired"
    return ApprovalView(
        approval_id=approval.approval_id,
        action_id=approval.action_id,
        snapshot_hash=approval.snapshot_hash,
        parameter_hash=approval.parameter_hash,
        expires_at=approval.expires_at,
        status=cast(ApprovalStatus, status),
        version=approval.version,
    )


def get_approval(
    uow: ClassroomV2UnitOfWork, *, owner_user_id: str, run_id: str, approval_id: str
) -> ApprovalView:
    approval = uow.get_approval(approval_id)
    if (
        approval is None
        or approval.owner_user_id != owner_user_id
        or approval.run_id != run_id
    ):
        raise AppError(code="NOT_FOUND", message="Approval not found", status_code=404)
    return _view(approval)


def register_fixed_snapshot_approval(
    uow: ClassroomV2UnitOfWork,
    *,
    snapshot_port: PracticeSnapshotPort,
    claim: LeaseClaim,
    semantic_slot: str,
    practice_id: str,
    snapshot_id: str,
    snapshot_hash: str,
    parameter_hash: str,
    resource_policy_version: str,
    authorization_version: str,
    checkpoint_confirmed: bool,
    ttl_seconds: int = 600,
) -> ApprovalView:
    if not checkpoint_confirmed:
        raise AppError(
            code="CONFLICT_REJECT", message="checkpoint wait not confirmed", status_code=409
        )
    if not all(
        (
            semantic_slot, practice_id, snapshot_id, snapshot_hash,
            parameter_hash, resource_policy_version, authorization_version,
        )
    ):
        raise AppError(
            code="VALIDATION_ERROR", message="fixed snapshot binding incomplete", status_code=400
        )
    policy = classroom_execution_policy()
    if resource_policy_version != policy.version:
        raise AppError(
            code="CONFLICT_REJECT", message="resource policy version changed", status_code=409
        )
    run_id = claim.run_id
    run = uow.get_run(run_id)
    if run is None:
        raise AppError(code="NOT_FOUND", message="run not found", status_code=404)
    job = uow.lock_job(run_id)
    thread = uow.lock_thread(run.thread_id)
    if thread is None or thread.active_run_id != run_id:
        raise AppError(
            code="CONFLICT_REJECT", message="thread does not own active run", status_code=409
        )
    prior_action = uow.find_action_by_slot(run_id=run_id, semantic_slot=semantic_slot)
    if prior_action is not None:
        prior_approval = uow.find_approval_by_action(prior_action.action_id)
        if (
            prior_approval is not None
            and prior_action.practice_id == practice_id
            and prior_action.snapshot_id == snapshot_id
            and prior_action.snapshot_hash == snapshot_hash
            and prior_action.parameter_hash == parameter_hash
            and prior_action.resource_policy_version == resource_policy_version
        ):
            return _view(prior_approval)
        raise AppError(
            code="CONFLICT_REJECT", message="semantic slot already bound", status_code=409
        )
    run = uow.lock_run(run_id)
    if run is None or run.status != "running":
        raise AppError(code="CONFLICT_REJECT", message="run is not running", status_code=409)
    assert_v2_writes_allowed(run.owner_user_id, surface="journal")
    snapshot = snapshot_port.resolve_fixed_snapshot(
        owner_user_id=run.owner_user_id,
        practice_id=practice_id,
        snapshot_id=snapshot_id,
        snapshot_hash=snapshot_hash,
    )
    if snapshot.language not in policy.languages:
        raise AppError(
            code="UNSUPPORTED_LANGUAGE", message="snapshot language unsupported", status_code=422
        )
    attempt = uow.get_attempt(run_id=run_id, attempt_no=claim.attempt_no)
    if (
        job is None
        or job.status != "running"
        or job.worker_id != claim.worker_id
        or job.fencing_token != claim.fencing_token
        or job.attempt_no != claim.attempt_no
        or job.lease_until is None
        or job.lease_until <= datetime.now(UTC)
        or attempt is None
        or attempt.fencing_token != claim.fencing_token
    ):
        raise AppError(code="STALE_FENCING", message="run job lease is stale", status_code=409)
    action_id = f"act_{uuid.uuid4().hex[:16]}"
    approval_id = f"apr_{uuid.uuid4().hex[:16]}"
    action = ActionRecord(
        action_id=action_id,
        run_id=run_id,
        owner_user_id=run.owner_user_id,
        semantic_slot=semantic_slot,
        practice_id=practice_id,
        snapshot_id=snapshot_id,
        snapshot_hash=snapshot_hash,
        parameter_hash=parameter_hash,
        resource_policy_version=resource_policy_version,
    )
    approval = ApprovalRecord(
        approval_id=approval_id,
        action_id=action_id,
        run_id=run_id,
        owner_user_id=run.owner_user_id,
        actor_user_id=run.owner_user_id,
        snapshot_hash=snapshot_hash,
        parameter_hash=parameter_hash,
        resource_policy_version=resource_policy_version,
        business_version=thread.business_version,
        curriculum_version=thread.curriculum_version,
        authorization_version=authorization_version,
        expires_at=datetime.now(UTC) + timedelta(seconds=ttl_seconds),
    )
    run.status = "waiting"
    job.status = "waiting"
    job.lease_until = None
    job.worker_id = None
    seq = uow.next_journal_seq(run.thread_id)
    event = JournalEventRecord(
        event_id=f"evt_{uuid.uuid4().hex[:16]}",
        thread_id=run.thread_id,
        seq=seq,
        event_type="approval.requested",
        payload={"run_id": run_id, "approval_id": approval_id, "action_id": action_id},
        run_id=run_id,
    )
    thread.event_head = seq
    uow.save_action(action)
    uow.save_approval(approval)
    uow.save_run(run)
    uow.save_job(job)
    uow.save_thread(thread)
    uow.append_journal(event)
    uow.append_outbox(event_id=event.event_id, run_id=run_id, event_type=event.event_type)
    uow.commit()
    return _view(approval)


def decide_approval(
    uow: ClassroomV2UnitOfWork,
    *,
    owner_user_id: str,
    run_id: str,
    approval_id: str,
    command: ApprovalDecisionCommand,
    idempotency_key: str,
    authorization_version: str,
) -> ApprovalView:
    if not idempotency_key.strip():
        raise AppError(code="VALIDATION_ERROR", message="Idempotency-Key required", status_code=400)
    approval = uow.lock_approval(approval_id)
    if (
        approval is None
        or approval.owner_user_id != owner_user_id
        or approval.actor_user_id != owner_user_id
        or approval.run_id != run_id
    ):
        raise AppError(code="NOT_FOUND", message="Approval not found", status_code=404)
    if approval.decision_key == idempotency_key:
        if approval.decision != command.decision:
            raise AppError(
                code="IDEMPOTENCY_CONFLICT", message="Decision key reused", status_code=409
            )
        return _view(approval)
    if approval.status != "pending" or approval.version != command.expected_version:
        raise AppError(
            code="CONFLICT_REJECT", message="Approval state/version changed", status_code=409
        )
    run = uow.get_run(run_id)
    action = uow.get_action(approval.action_id)
    if run is None or action is None:
        raise AppError(code="CONFLICT_REJECT", message="Approval binding missing", status_code=409)
    thread = uow.lock_thread(run.thread_id)
    if thread is None:
        raise AppError(code="CONFLICT_REJECT", message="Thread missing", status_code=409)
    run = uow.lock_run(run_id)
    if run is None:
        raise AppError(code="CONFLICT_REJECT", message="Run missing", status_code=409)
    assert_v2_writes_allowed(owner_user_id, surface="journal")
    if approval.expires_at <= datetime.now(UTC):
        approval.status = "expired"
        action.status = "expired"
    elif (
        run.status != "waiting" or thread.active_run_id != run_id
        or thread.business_version != approval.business_version
        or thread.curriculum_version != approval.curriculum_version
        or authorization_version != approval.authorization_version
        or action.status != "proposed"
        or action.snapshot_hash != approval.snapshot_hash
        or action.parameter_hash != approval.parameter_hash
        or action.resource_policy_version != approval.resource_policy_version
        or approval.resource_policy_version != classroom_execution_policy().version
    ):
        raise AppError(
            code="CONFLICT_REJECT",
            message="Approval binding changed; new approval required",
            status_code=409,
        )
    else:
        approval.status = "approved" if command.decision == "approve" else "rejected"
        action.status = approval.status
    approval.version += 1
    approval.decision_key = idempotency_key
    approval.decision = command.decision
    seq = uow.next_journal_seq(run.thread_id)
    event = JournalEventRecord(
        event_id=f"evt_{uuid.uuid4().hex[:16]}",
        thread_id=run.thread_id,
        seq=seq,
        event_type=f"approval.{approval.status}",
        payload={
            "run_id": run_id,
            "approval_id": approval_id,
            "action_id": action.action_id,
            "status": approval.status,
        },
        run_id=run_id,
    )
    thread.event_head = seq
    uow.save_approval(approval)
    uow.save_action(action)
    uow.save_thread(thread)
    uow.append_journal(event)
    uow.append_outbox(event_id=event.event_id, run_id=run_id, event_type=event.event_type)
    uow.commit()
    return _view(approval)
