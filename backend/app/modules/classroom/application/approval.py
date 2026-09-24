"""Fixed snapshot approval ledger and guarded sandbox dispatch handoff."""

from __future__ import annotations

import hashlib
import uuid
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import Any, cast

from app.core.config import Settings
from app.core.errors import AppError
from app.core.jobs import new_execution_token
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
from app.modules.practice.public import (
    classroom_execution_policy,
    require_classroom_dispatch_ready,
)
from app.runtime.execution.lease import LeaseClaim


@dataclass(frozen=True, slots=True)
class SandboxDispatchIntent:
    """Committed one-time dispatch intent returned to the trusted dispatcher."""

    action_id: str
    approval_id: str
    run_id: str
    owner_user_id: str
    practice_id: str
    snapshot_id: str
    snapshot_hash: str
    parameter_hash: str
    resource_policy_version: str
    execution_token: str
    execution_expires_at: datetime
    attempt_no: int
    fencing_token: int


@dataclass(frozen=True, slots=True)
class SandboxResultReceipt:
    """Bounded result fact accepted by the internal result-ingest path."""

    action_id: str
    run_id: str
    status: str
    received_at: datetime
    late: bool
    replayed: bool = False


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
    attempt.status = "waiting"
    attempt.lease_until = None
    attempt.worker_id = None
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
    uow.save_attempt(attempt)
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


def consume_approved_action(
    uow: ClassroomV2UnitOfWork,
    *,
    snapshot_port: PracticeSnapshotPort,
    approval_id: str,
    authorization_version: str,
    settings: Settings | None = None,
) -> SandboxDispatchIntent:
    """CAS-consume an approval and persist exactly one sandbox dispatch token."""
    policy = require_classroom_dispatch_ready(settings)
    now = datetime.now(UTC)
    approval = uow.lock_approval(approval_id)
    if approval is None:
        raise AppError(code="NOT_FOUND", message="Approval not found", status_code=404)
    action = uow.lock_action(approval.action_id)
    run = uow.lock_run(approval.run_id)
    if action is None or run is None or action.run_id != run.run_id:
        raise AppError(code="CONFLICT_REJECT", message="Approval binding missing", status_code=409)
    if approval.status == "consumed" and action.execution_token and action.execution_expires_at:
        attempt = uow.get_attempt(run_id=run.run_id, attempt_no=run.active_attempt)
        return _dispatch_intent(approval, action, run, attempt)
    if approval.status != "approved":
        raise AppError(
            code="CONFLICT_REJECT",
            message="Approval is not ready for dispatch",
            status_code=409,
            details={"status": approval.status},
        )
    thread = uow.lock_thread(run.thread_id)
    job = uow.lock_job(run.run_id)
    attempt = uow.get_attempt(run_id=run.run_id, attempt_no=run.active_attempt)
    if thread is None or job is None or attempt is None:
        raise AppError(code="CONFLICT_REJECT", message="Dispatch binding missing", status_code=409)
    assert_v2_writes_allowed(run.owner_user_id, surface="business")
    if (
        approval.expires_at <= now
        or run.status != "waiting"
        or thread.active_run_id != run.run_id
        or thread.business_version != approval.business_version
        or thread.curriculum_version != approval.curriculum_version
        or authorization_version != approval.authorization_version
        or action.status != "approved"
        or action.snapshot_hash != approval.snapshot_hash
        or action.parameter_hash != approval.parameter_hash
        or action.resource_policy_version != approval.resource_policy_version
        or approval.resource_policy_version != policy.version
        or job.status != "waiting"
        or job.worker_id is not None
        or job.lease_until is not None
        or attempt.status != "waiting"
        or attempt.worker_id is not None
        or attempt.lease_until is not None
        or attempt.fencing_token <= 0
    ):
        raise AppError(
            code="CONFLICT_REJECT",
            message="Approval binding changed; new approval required",
            status_code=409,
        )
    snapshot = snapshot_port.resolve_fixed_snapshot(
        owner_user_id=run.owner_user_id,
        practice_id=action.practice_id,
        snapshot_id=action.snapshot_id,
        snapshot_hash=action.snapshot_hash,
    )
    if snapshot.language not in policy.languages:
        raise AppError(
            code="UNSUPPORTED_LANGUAGE", message="snapshot language unsupported", status_code=422
        )
    token = new_execution_token()
    approval.status = "consumed"
    approval.consumed_at = now
    approval.version += 1
    action.status = "dispatched"
    action.version += 1
    action.execution_token = token
    action.execution_audience = "sandbox-worker"
    action.execution_nonce = uuid.uuid4().hex
    action.execution_expires_at = approval.expires_at
    job.side_effect_dispatched = True
    seq = uow.next_journal_seq(thread.thread_id)
    event = JournalEventRecord(
        event_id=f"evt_{uuid.uuid4().hex[:16]}",
        thread_id=thread.thread_id,
        seq=seq,
        event_type="sandbox.dispatch_requested",
        payload={
            "run_id": run.run_id,
            "action_id": action.action_id,
            "approval_id": approval.approval_id,
            "execution_token_fingerprint": _token_fingerprint(token),
            "resource_policy_version": policy.version,
        },
        run_id=run.run_id,
    )
    thread.event_head = seq
    uow.save_approval(approval)
    uow.save_action(action)
    uow.save_job(job)
    uow.save_thread(thread)
    uow.append_journal(event)
    uow.append_outbox(event_id=event.event_id, run_id=run.run_id, event_type=event.event_type)
    uow.commit()
    return _dispatch_intent(approval, action, run, attempt)


def ingest_sandbox_result(
    uow: ClassroomV2UnitOfWork,
    *,
    action_id: str,
    execution_token: str,
    result_payload: dict[str, Any],
    idempotency_key: str,
) -> SandboxResultReceipt:
    """Accept a bounded sandbox fact; never resumes a graph or writes a message."""
    if not idempotency_key.strip():
        raise AppError(code="VALIDATION_ERROR", message="Idempotency-Key required", status_code=400)
    action = uow.lock_action(action_id)
    if (
        action is None
        or action.execution_token != execution_token
        or action.execution_audience != "sandbox-worker"
        or not action.execution_nonce
    ):
        raise AppError(
            code="TOOL_TOKEN_REJECT", message="execution token mismatch", status_code=401
        )
    run = uow.lock_run(action.run_id)
    if run is None or run.owner_user_id != action.owner_user_id:
        raise AppError(
            code="TOOL_TOKEN_REJECT", message="action/run binding mismatch", status_code=401
        )
    assert_v2_writes_allowed(action.owner_user_id, surface="business")
    if action.result_idempotency_key is not None:
        if action.result_idempotency_key == idempotency_key:
            return SandboxResultReceipt(
                action_id=action.action_id,
                run_id=run.run_id,
                status=action.result_status or "unknown",
                received_at=action.result_received_at or datetime.now(UTC),
                late=run.status in {"cancelled", "failed", "succeeded"},
                replayed=True,
            )
        raise AppError(
            code="TOOL_IDEMPOTENCY_CONFLICT",
            message="result idempotency key conflict",
            status_code=409,
        )
    if action.status not in {"dispatched", "reconciling"}:
        raise AppError(
            code="CONFLICT_REJECT",
            message="action is not awaiting a result",
            status_code=409,
        )
    now = datetime.now(UTC)
    bounded = _bound_sandbox_result(result_payload)
    status = str(bounded["status"])
    late = bool(
        action.execution_expires_at is not None and now > action.execution_expires_at
    ) or run.status in {"cancelled", "failed", "succeeded"}
    action.result_idempotency_key = idempotency_key
    action.result_status = status
    action.result_payload = bounded
    action.result_received_at = now
    action.status = "reconciling" if status == "unknown" else status
    action.version += 1
    thread = uow.lock_thread(run.thread_id)
    if thread is None:
        raise AppError(code="CONFLICT_REJECT", message="Thread missing", status_code=409)
    seq = uow.next_journal_seq(thread.thread_id)
    event = JournalEventRecord(
        event_id=f"evt_{uuid.uuid4().hex[:16]}",
        thread_id=thread.thread_id,
        seq=seq,
        event_type="sandbox.result_received",
        payload={
            "run_id": run.run_id,
            "action_id": action.action_id,
            "status": status,
            "late": late,
        },
        run_id=run.run_id,
    )
    thread.event_head = seq
    uow.save_action(action)
    uow.save_thread(thread)
    uow.append_journal(event)
    uow.append_outbox(event_id=event.event_id, run_id=run.run_id, event_type=event.event_type)
    uow.commit()
    return SandboxResultReceipt(
        action_id=action.action_id,
        run_id=run.run_id,
        status=status,
        received_at=now,
        late=late,
    )


def _dispatch_intent(
    approval: ApprovalRecord, action: ActionRecord, run: Any, attempt: Any = None
) -> SandboxDispatchIntent:
    if action.execution_token is None or action.execution_expires_at is None:
        raise AppError(code="CONFLICT_REJECT", message="dispatch token missing", status_code=409)
    attempt_no = max(int(run.active_attempt), 1)
    return SandboxDispatchIntent(
        action_id=action.action_id,
        approval_id=approval.approval_id,
        run_id=run.run_id,
        owner_user_id=run.owner_user_id,
        practice_id=action.practice_id,
        snapshot_id=action.snapshot_id,
        snapshot_hash=action.snapshot_hash,
        parameter_hash=action.parameter_hash,
        resource_policy_version=action.resource_policy_version,
        execution_token=action.execution_token,
        execution_expires_at=action.execution_expires_at,
        attempt_no=attempt_no,
        fencing_token=int(attempt.fencing_token) if attempt is not None else 0,
    )


def _token_fingerprint(token: str) -> str:
    return hashlib.sha256(token.encode("utf-8")).hexdigest()[:16]


def _bound_sandbox_result(payload: dict[str, Any]) -> dict[str, Any]:
    status = str(payload.get("status") or "unknown")
    if status not in {"succeeded", "failed", "timeout", "unknown"}:
        status = "unknown"
    bounded: dict[str, Any] = {"status": status}
    for key in ("detail", "stdout", "stderr"):
        value = payload.get(key)
        if isinstance(value, str) and value:
            bounded[key] = value[:2000]
    tests = payload.get("test_results")
    if isinstance(tests, list):
        bounded_tests: list[dict[str, Any]] = []
        for item in tests[:100]:
            if not isinstance(item, dict) or item.get("test_id") is None:
                continue
            test: dict[str, Any] = {
                "test_id": str(item["test_id"])[:128],
                "passed": bool(item.get("passed")),
            }
            if item.get("message") is not None:
                test["message"] = str(item["message"])[:512]
            bounded_tests.append(test)
        bounded["test_results"] = bounded_tests
    return bounded
