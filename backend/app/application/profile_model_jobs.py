"""Durable profile-model jobs shared by the API and agent worker."""

from __future__ import annotations

import secrets
import threading
import time
from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Any, Literal

from sqlalchemy import select

from app.adapters.db.durable import upsert_durable
from app.adapters.db.engine import get_session_factory, session_scope
from app.adapters.db.models import DurableRecord

PROFILE_MODEL_JOB_KIND = "profile_model_job"
ProfileModelOperation = Literal["chat", "regenerate"]


@dataclass(frozen=True, slots=True)
class ProfileModelJob:
    job_id: str
    user_id: str
    operation: ProfileModelOperation
    status: str
    message: str | None = None
    locale: str | None = None
    result: dict[str, Any] | None = None
    error: dict[str, Any] | None = None


_memory_lock = threading.Lock()
_memory_jobs: dict[str, dict[str, Any]] = {}


def enqueue_profile_model_job(
    *,
    user_id: str,
    operation: ProfileModelOperation,
    message: str | None = None,
    locale: str | None = None,
) -> str:
    job_id = f"pmjob_{secrets.token_urlsafe(12)}"
    payload: dict[str, Any] = {
        "job_id": job_id,
        "user_id": user_id,
        "operation": operation,
        "status": "queued",
        "message": message,
        "locale": locale,
        "result": None,
        "error": None,
        "created_at": datetime.now(UTC).isoformat(),
    }
    with _memory_lock:
        _memory_jobs[job_id] = dict(payload)
    if get_session_factory() is not None:
        upsert_durable(
            kind=PROFILE_MODEL_JOB_KIND,
            doc_id=job_id,
            owner_user_id=user_id,
            payload=payload,
        )
    return job_id


def get_profile_model_job(job_id: str, *, user_id: str | None = None) -> ProfileModelJob | None:
    payload = _read_payload(job_id)
    if payload is None:
        return None
    if user_id is not None and str(payload.get("user_id") or "") != user_id:
        return None
    return _to_job(payload)


def claim_profile_model_job(worker_id: str) -> ProfileModelJob | None:
    factory = get_session_factory()
    if factory is None:
        with _memory_lock:
            for payload in _memory_jobs.values():
                if payload.get("status") == "queued":
                    payload["status"] = "running"
                    payload["worker_id"] = worker_id
                    return _to_job(payload)
        return None

    with session_scope() as session:
        rows = session.scalars(
            select(DurableRecord)
            .where(DurableRecord.kind == PROFILE_MODEL_JOB_KIND)
            .with_for_update(skip_locked=True)
        ).all()
        for row in rows:
            payload = dict(row.payload or {})
            if payload.get("status") != "queued":
                continue
            payload["status"] = "running"
            payload["worker_id"] = worker_id
            row.payload = payload
            row.updated_at = datetime.now(UTC)
            with _memory_lock:
                _memory_jobs[str(row.doc_id)] = dict(payload)
            return _to_job(payload)
    return None


def complete_profile_model_job(
    job_id: str,
    *,
    result: dict[str, Any] | None = None,
    error: dict[str, Any] | None = None,
) -> None:
    status = "succeeded" if error is None else "failed"
    with _memory_lock:
        payload = _memory_jobs.get(job_id)
        if payload is None:
            return
        payload.update({"status": status, "result": result, "error": error})
        owner_id = str(payload.get("user_id") or "")
        snapshot = dict(payload)
    if get_session_factory() is not None:
        upsert_durable(
            kind=PROFILE_MODEL_JOB_KIND,
            doc_id=job_id,
            owner_user_id=owner_id,
            payload=snapshot,
        )


def wait_for_profile_model_job(
    job_id: str,
    *,
    user_id: str,
    timeout_seconds: float = 90.0,
    cancelled: Callable[[], None] | None = None,
) -> ProfileModelJob:
    deadline = time.monotonic() + timeout_seconds
    while time.monotonic() < deadline:
        job = get_profile_model_job(job_id, user_id=user_id)
        if job is None:
            raise RuntimeError("profile model job disappeared")
        if job.status in {"succeeded", "failed"}:
            return job
        if cancelled is not None:
            cancelled()
        time.sleep(0.1)
    raise TimeoutError("profile model worker did not finish the job")


def _read_payload(job_id: str) -> dict[str, Any] | None:
    factory = get_session_factory()
    if factory is not None:
        with session_scope() as session:
            row = session.get(DurableRecord, {"kind": PROFILE_MODEL_JOB_KIND, "doc_id": job_id})
            if row is not None:
                payload = dict(row.payload or {})
                with _memory_lock:
                    _memory_jobs[job_id] = dict(payload)
                return payload
    with _memory_lock:
        cached = _memory_jobs.get(job_id)
        return dict(cached) if cached is not None else None


def _to_job(payload: dict[str, Any]) -> ProfileModelJob:
    operation = str(payload.get("operation") or "chat")
    if operation not in {"chat", "regenerate"}:
        operation = "chat"
    return ProfileModelJob(
        job_id=str(payload.get("job_id") or ""),
        user_id=str(payload.get("user_id") or ""),
        operation=operation,  # type: ignore[arg-type]
        status=str(payload.get("status") or "queued"),
        message=str(payload["message"]) if payload.get("message") is not None else None,
        locale=str(payload["locale"]) if payload.get("locale") is not None else None,
        result=dict(payload["result"]) if isinstance(payload.get("result"), dict) else None,
        error=dict(payload["error"]) if isinstance(payload.get("error"), dict) else None,
    )
