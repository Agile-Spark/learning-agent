"""跨进程 Classroom 固定快照派发器。

API 只在事务内登记 outbox；本处理器在 Sandbox Worker 进程中领取租约，
读取不可变快照，调用隔离执行器，再通过内部结果摄取用例写回事实。
"""

from __future__ import annotations

import logging
from collections.abc import Callable
from datetime import UTC, datetime
from typing import Any

import httpx

from app.adapters.sandbox.factory import get_sandbox_adapter
from app.core.config import get_settings
from app.modules.classroom.adapters import resolve_classroom_v2_store_factory
from app.modules.classroom.ports import SandboxDispatchOutboxRecord
from app.modules.classroom.public import ClassroomV2Facade
from app.modules.practice.ports import PracticeSnapshotPort
from app.modules.practice.public import get_practice_snapshot_port
from app.ports.sandbox import SandboxExecuteRequest

logger = logging.getLogger(__name__)
ResultSink = Callable[..., None]


def _ingest_result_over_internal_api(
    action_id: str,
    execution_token: str,
    result_payload: dict[str, Any],
    idempotency_key: str,
) -> None:
    settings = get_settings()
    token = (settings.sandbox_result_ingest_token or "").strip()
    if not token:
        raise RuntimeError("SANDBOX_RESULT_INGEST_TOKEN is required")
    url = (
        settings.sandbox_result_ingest_base_url.rstrip("/")
        + f"/api/v2/internal/classroom/actions/{action_id}/result"
    )
    response = httpx.post(
        url,
        headers={
            "X-Sandbox-Worker-Token": token,
            "Idempotency-Key": idempotency_key,
        },
        json={"execution_token": execution_token, "result": result_payload},
        timeout=10.0,
    )
    if response.status_code >= 400:
        raise RuntimeError(f"sandbox result ingest failed status={response.status_code}")


def _direct_result_sink(
    factory: Any, action_id: str, execution_token: str, result_payload: dict[str, Any], key: str
) -> None:
    ClassroomV2Facade(factory).ingest_sandbox_result(
        action_id=action_id,
        execution_token=execution_token,
        result_payload=result_payload,
        idempotency_key=key,
    )


def _result_sink(factory: Any, sink: ResultSink | None) -> ResultSink:
    if sink is not None:
        return sink
    if get_settings().app_env == "test":
        def direct_sink(
            action_id: str,
            execution_token: str,
            result_payload: dict[str, Any],
            idempotency_key: str,
        ) -> None:
            _direct_result_sink(
                factory,
                action_id,
                execution_token,
                result_payload,
                idempotency_key,
            )

        return direct_sink
    return _ingest_result_over_internal_api


def _ack(
    record: SandboxDispatchOutboxRecord,
    *,
    worker_id: str,
    delivered: bool,
    store_factory: Any | None = None,
) -> None:
    factory = store_factory or resolve_classroom_v2_store_factory()
    uow = factory.begin()
    try:
        uow.ack_sandbox_dispatch(
            event_id=record.event_id, worker_id=worker_id, delivered=delivered
        )
        uow.commit()
    except Exception:
        uow.rollback()
        raise


def _record_unknown(
    record: SandboxDispatchOutboxRecord,
    *,
    worker_id: str,
    action_id: str,
    token: str,
    detail: str,
    store_factory: Any | None = None,
    result_sink: ResultSink | None = None,
) -> None:
    factory = store_factory or resolve_classroom_v2_store_factory()
    _result_sink(factory, result_sink)(
        action_id=action_id,
        execution_token=token,
        result_payload={"status": "unknown", "detail": detail},
        idempotency_key=f"{record.event_id}:unknown",
    )
    _ack(record, worker_id=worker_id, delivered=True, store_factory=factory)


def process_classroom_sandbox_dispatch(
    record: SandboxDispatchOutboxRecord,
    *,
    worker_id: str,
    sandbox: Any | None = None,
    store_factory: Any | None = None,
    snapshot_port: PracticeSnapshotPort | None = None,
    result_sink: ResultSink | None = None,
) -> dict[str, Any]:
    """处理一个已领取 outbox；外部调用失败时保留事件等待租约接管。"""
    factory = store_factory or resolve_classroom_v2_store_factory()
    uow = factory.begin()
    action_id = str(record.payload.get("action_id") or "")
    action = uow.get_action(action_id) if action_id else None
    run = uow.get_run(record.run_id)
    if action is None or run is None:
        uow.rollback()
        _ack(record, worker_id=worker_id, delivered=True, store_factory=factory)
        return {"ok": False, "error": "dispatch_binding_missing"}
    token = action.execution_token or ""
    if action.result_idempotency_key is not None:
        uow.rollback()
        _ack(record, worker_id=worker_id, delivered=True, store_factory=factory)
        return {"ok": True, "status": action.result_status or "unknown", "replayed": True}
    if not token or action.execution_audience != "sandbox-worker" or not action.execution_nonce:
        uow.rollback()
        _ack(record, worker_id=worker_id, delivered=True, store_factory=factory)
        return {"ok": False, "error": "execution_grant_invalid"}
    if (
        action.execution_expires_at is not None
        and datetime.now(UTC) > action.execution_expires_at
    ):
        uow.rollback()
        _record_unknown(
            record,
            worker_id=worker_id,
            action_id=action.action_id,
            token=token,
            detail="dispatch_token_expired",
            store_factory=factory,
            result_sink=result_sink,
        )
        return {"ok": False, "status": "unknown", "detail": "dispatch_token_expired"}
    if run.status in {"cancelled", "failed", "succeeded", "reconciling"}:
        uow.rollback()
        _record_unknown(
            record,
            worker_id=worker_id,
            action_id=action.action_id,
            token=token,
            detail=f"run_{run.status}",
            store_factory=factory,
            result_sink=result_sink,
        )
        return {"ok": False, "status": "unknown", "detail": f"run_{run.status}"}
    attempt = uow.get_attempt(run_id=run.run_id, attempt_no=run.active_attempt)
    uow.rollback()

    snapshot = (snapshot_port or get_practice_snapshot_port()).resolve_fixed_snapshot(
        owner_user_id=run.owner_user_id,
        practice_id=action.practice_id,
        snapshot_id=action.snapshot_id,
        snapshot_hash=action.snapshot_hash,
    )
    reader = snapshot_port or get_practice_snapshot_port()
    read_content = getattr(reader, "read_fixed_snapshot_content", None)
    source_text = (
        read_content(
            owner_user_id=run.owner_user_id,
            practice_id=action.practice_id,
            snapshot_id=action.snapshot_id,
            snapshot_hash=action.snapshot_hash,
        )
        if callable(read_content)
        else None
    )
    if not isinstance(source_text, str):
        _record_unknown(
            record,
            worker_id=worker_id,
            action_id=action.action_id,
            token=token,
            detail="fixed_snapshot_content_unavailable",
            store_factory=factory,
            result_sink=result_sink,
        )
        return {"ok": False, "status": "unknown", "detail": "fixed_snapshot_content_unavailable"}

    adapter = sandbox or get_sandbox_adapter()
    result = adapter.execute(
        SandboxExecuteRequest(
            practice_id=action.practice_id,
            run_id=run.run_id,
            language=snapshot.language,
            source_checksum=action.snapshot_hash,
            source_text=source_text,
            quota_units=1,
        )
    )
    _result_sink(factory, result_sink)(
        action_id=action.action_id,
        execution_token=token,
        result_payload=result.to_result_json(),
        idempotency_key=f"{record.event_id}:result",
    )
    receipt_status = result.status
    _ack(record, worker_id=worker_id, delivered=True, store_factory=factory)
    logger.info(
        "classroom_sandbox_dispatch_done event_id=%s action_id=%s status=%s attempt=%s",
        record.event_id,
        action.action_id,
        receipt_status,
        attempt.attempt_no if attempt is not None else 0,
    )
    return {"ok": True, "status": receipt_status, "action_id": action.action_id}


def drain_classroom_sandbox_dispatch(
    *,
    max_jobs: int = 16,
    worker_id: str,
    sandbox: Any | None = None,
    store_factory: Any | None = None,
    snapshot_port: PracticeSnapshotPort | None = None,
    result_sink: ResultSink | None = None,
) -> int:
    """领取并处理待派发事件；失败保留租约，等待过期后接管。"""
    processed = 0
    for _ in range(max_jobs):
        factory = store_factory or resolve_classroom_v2_store_factory()
        uow = factory.begin()
        record = uow.claim_sandbox_dispatch(worker_id=worker_id)
        if record is None:
            uow.rollback()
            break
        uow.commit()
        try:
            process_classroom_sandbox_dispatch(
                record,
                worker_id=worker_id,
                sandbox=sandbox,
                store_factory=factory,
                snapshot_port=snapshot_port,
                result_sink=result_sink,
            )
        except Exception:
            logger.exception(
                "classroom_sandbox_dispatch_failed event_id=%s attempts=%s",
                record.event_id,
                record.attempts,
            )
            try:
                _ack(
                    record,
                    worker_id=worker_id,
                    delivered=False,
                    store_factory=factory,
                )
            except Exception:
                logger.exception("classroom_sandbox_dispatch_release_failed")
            processed += 1
            break
        processed += 1
        # Keep one failed delivery for the next poll/lease window. Retrying the
        # same event in this loop can spin and repeat an external side effect.
        if not _dispatch_succeeded(record, factory):
            break
    return processed


def _dispatch_succeeded(record: SandboxDispatchOutboxRecord, factory: Any) -> bool:
    """Return whether the claimed event is terminally acknowledged.

    A failed external call releases the lease, so the next worker poll can
    reclaim it. The current drain must stop before immediately reclaiming it.
    """
    uow = factory.begin()
    try:
        current = uow.get_action(str(record.payload.get("action_id") or ""))
        uow.rollback()
    except Exception:
        uow.rollback()
        return False
    return current is not None and current.result_idempotency_key is not None
