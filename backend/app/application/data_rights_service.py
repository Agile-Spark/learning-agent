"""Data rights use cases — export / deletion (T8.1 process-local MVP)."""

from __future__ import annotations

import json
from dataclasses import replace
from datetime import timedelta
from typing import Any

from app.core.auth import Principal, ensure_owner
from app.core.badges import get_badge_store
from app.core.classroom import get_checkpoint_store, get_thread_store
from app.core.config import get_settings
from app.core.data_rights import (
    DELETION_CONFIRM_TOKEN,
    DELETION_PRODUCT_MESSAGE,
    EVENT_DELETION_COMPLETED,
    EXPORT_PRODUCT_MESSAGE,
    KIND_DELETION,
    KIND_EXPORT,
    STATUS_COMPLETED,
    STATUS_FAILED,
    STATUS_PROCESSING,
    STATUS_QUEUED,
    DataRequestIdempotencyRecord,
    DataRequestRecord,
    DataRequestStore,
    DeletionAuditProof,
    assert_user_writes_allowed,
    get_data_rights_store,
    hash_user_id,
    new_data_request_id,
    new_object_key,
    utc_now,
)
from app.core.errors import AppError
from app.core.evidence import get_evidence_store
from app.core.goals import get_goal_store, hash_request_body
from app.core.mastery import get_mastery_unit
from app.core.practice import get_practice_store
from app.core.profiles import get_profile_store
from app.core.project import get_project_store
from app.core.sandbox_quota import get_sandbox_quota_gate
from app.core.session import get_session_store
from app.core.users import get_user_store

EXPORT_ROUTE = "POST /me/export"
DELETION_ROUTE = "POST /me/deletion"

AUDIT_DISCLAIMER = (
    "Process-local simulation only. Not a production deletion closed loop. "
    "Main-system terminal state target is typically within 72h (product SLA). "
    "Backups and vendor copies are not claimed to clear instantly."
)


def _require_idempotency_key(idempotency_key: str) -> str:
    key = (idempotency_key or "").strip()
    if not key:
        raise AppError(
            code="VALIDATION_ERROR",
            message="Idempotency-Key must be a non-empty string",
            status_code=400,
            details={"header": "Idempotency-Key"},
        )
    return key


def record_to_response(record: DataRequestRecord) -> dict[str, Any]:
    return record.to_public_dict()


class DataRightsService:
    """Export packaging + deletion purge against in-process stores."""

    def __init__(self, store: DataRequestStore | None = None) -> None:
        self._store_override = store

    @property
    def _store(self) -> DataRequestStore:
        return (
            self._store_override
            if self._store_override is not None
            else get_data_rights_store()
        )

    def get_request(
        self, principal: Principal, request_id: str
    ) -> DataRequestRecord:
        record = self._store.get(request_id)
        if record is None:
            raise AppError(
                code="NOT_FOUND",
                message="Resource not found",
                status_code=404,
            )
        ensure_owner(record.owner_user_id, principal)
        return record

    def create_export(
        self,
        principal: Principal,
        *,
        idempotency_key: str,
    ) -> tuple[DataRequestRecord, int]:
        assert_user_writes_allowed(principal.user_id)
        key = _require_idempotency_key(idempotency_key)
        body_hash = hash_request_body({"kind": KIND_EXPORT})
        existing = self._store.get_idempotency(principal.user_id, key)
        if existing is not None:
            if existing.route != EXPORT_ROUTE:
                raise AppError(
                    code="IDEMPOTENCY_CONFLICT",
                    message="Idempotency-Key already used for a different operation",
                    status_code=409,
                    details={"key": key, "route": existing.route},
                )
            if existing.request_hash != body_hash:
                raise AppError(
                    code="IDEMPOTENCY_CONFLICT",
                    message="Idempotency-Key reused with a different request body",
                    status_code=409,
                    details={"key": key},
                )
            record = self._store.get(existing.request_id)
            if record is None:
                raise AppError(
                    code="NOT_FOUND",
                    message="Resource not found",
                    status_code=404,
                )
            return record, existing.response_status

        now = utc_now()
        request_id = new_data_request_id()
        record = DataRequestRecord(
            id=request_id,
            owner_user_id=principal.user_id,
            kind=KIND_EXPORT,
            status=STATUS_QUEUED,
            created_at=now,
            updated_at=now,
            message=EXPORT_PRODUCT_MESSAGE,
        )
        self._store.put(record)

        if get_settings().data_rights_inline_process:
            record = self._process_export(record)
        else:
            record = self._store.put(
                replace(record, status=STATUS_PROCESSING, updated_at=utc_now())
            )

        body = record_to_response(record)
        self._store.put_idempotency(
            DataRequestIdempotencyRecord(
                owner_user_id=principal.user_id,
                key=key,
                request_hash=body_hash,
                route=EXPORT_ROUTE,
                request_id=record.id,
                response_status=202,
                response_body=body,
            )
        )
        return record, 202

    def create_deletion(
        self,
        principal: Principal,
        *,
        confirm: str,
        idempotency_key: str,
    ) -> tuple[DataRequestRecord, int]:
        key = _require_idempotency_key(idempotency_key)
        if (confirm or "").strip() != DELETION_CONFIRM_TOKEN:
            raise AppError(
                code="VALIDATION_ERROR",
                message=f'confirm must be exactly "{DELETION_CONFIRM_TOKEN}"',
                status_code=400,
                details={"field": "confirm", "expected": DELETION_CONFIRM_TOKEN},
            )

        body_hash = hash_request_body(
            {"kind": KIND_DELETION, "confirm": DELETION_CONFIRM_TOKEN}
        )
        existing = self._store.get_idempotency(principal.user_id, key)
        if existing is not None:
            if existing.route != DELETION_ROUTE:
                raise AppError(
                    code="IDEMPOTENCY_CONFLICT",
                    message="Idempotency-Key already used for a different operation",
                    status_code=409,
                    details={"key": key, "route": existing.route},
                )
            if existing.request_hash != body_hash:
                raise AppError(
                    code="IDEMPOTENCY_CONFLICT",
                    message="Idempotency-Key reused with a different request body",
                    status_code=409,
                    details={"key": key},
                )
            record = self._store.get(existing.request_id)
            if record is None:
                raise AppError(
                    code="NOT_FOUND",
                    message="Resource not found",
                    status_code=404,
                )
            return record, existing.response_status

        # Already frozen from a prior deletion → conflict (unless idempotent replay).
        if self._store.is_deletion_in_progress(principal.user_id):
            raise AppError(
                code="DELETION_IN_PROGRESS",
                message="Account deletion is already in progress",
                status_code=409,
            )

        now = utc_now()
        request_id = new_data_request_id()
        record = DataRequestRecord(
            id=request_id,
            owner_user_id=principal.user_id,
            kind=KIND_DELETION,
            status=STATUS_QUEUED,
            created_at=now,
            updated_at=now,
            message=DELETION_PRODUCT_MESSAGE,
        )
        self._store.put(record)
        # Freeze writes immediately (architecture DELETION_IN_PROGRESS).
        self._store.mark_deletion_frozen(principal.user_id)

        if get_settings().data_rights_inline_process:
            record = self._process_deletion(record)
        else:
            record = self._store.put(
                replace(record, status=STATUS_PROCESSING, updated_at=utc_now())
            )

        body = record_to_response(record)
        self._store.put_idempotency(
            DataRequestIdempotencyRecord(
                owner_user_id=principal.user_id,
                key=key,
                request_hash=body_hash,
                route=DELETION_ROUTE,
                request_id=record.id,
                response_status=202,
                response_body=body,
            )
        )
        return record, 202

    def download_export(
        self, principal: Principal, request_id: str
    ) -> tuple[bytes, str, str]:
        """Return (content, content_type, filename). Auth + owner required."""
        record = self.get_request(principal, request_id)
        if record.kind != KIND_EXPORT:
            raise AppError(
                code="NOT_FOUND",
                message="Resource not found",
                status_code=404,
            )
        if record.status != STATUS_COMPLETED or not record.object_key:
            raise AppError(
                code="STATE_TRANSITION_DENIED",
                message="Export is not ready for download",
                status_code=422,
                details={"status": record.status},
            )
        if (
            record.download_expires_at is None
            or record.download_expires_at <= utc_now()
        ):
            raise AppError(
                code="NOT_FOUND",
                message="Export download expired or unavailable",
                status_code=404,
                details={"reason": "download_ttl_expired"},
            )
        stored = self._store.objects.get(record.object_key)
        if stored is None:
            raise AppError(
                code="NOT_FOUND",
                message="Export object not found",
                status_code=404,
            )
        filename = f"{record.id}.json"
        return stored.content, stored.content_type, filename

    def _process_export(self, record: DataRequestRecord) -> DataRequestRecord:
        working = self._store.put(
            replace(record, status=STATUS_PROCESSING, updated_at=utc_now())
        )
        try:
            payload = self._build_export_payload(working.owner_user_id)
            raw = json.dumps(
                payload, ensure_ascii=False, indent=2, sort_keys=True
            ).encode("utf-8")
            object_key = new_object_key(
                user_id=working.owner_user_id, request_id=working.id
            )
            stored = self._store.objects.put(object_key=object_key, content=raw)
            ttl = get_settings().data_export_download_ttl_seconds
            expires = utc_now() + timedelta(seconds=ttl)
            return self._store.put(
                replace(
                    working,
                    status=STATUS_COMPLETED,
                    updated_at=utc_now(),
                    object_key=object_key,
                    checksum_sha256=stored.checksum_sha256,
                    download_expires_at=expires,
                    message=EXPORT_PRODUCT_MESSAGE,
                )
            )
        except Exception as exc:  # noqa: BLE001 — surface as failed request
            return self._store.put(
                replace(
                    working,
                    status=STATUS_FAILED,
                    updated_at=utc_now(),
                    error_code="EXPORT_FAILED",
                    message=f"Export failed (process-local): {type(exc).__name__}",
                )
            )

    def _build_export_payload(self, user_id: str) -> dict[str, Any]:
        user = get_user_store().get(user_id)
        profile = get_profile_store().get(user_id)
        goals = get_goal_store().list_for_owner(user_id)
        practices, _ = get_practice_store().list_sessions_for_user(
            user_id, limit=100
        )
        badges = get_badge_store().list_for_user(user_id)
        projects: list[dict[str, Any]] = []
        for goal in goals:
            project = get_project_store().get_project_by_goal(goal.id)
            if project is None:
                continue
            stages = get_project_store().list_stages_for_goal(goal.id)
            projects.append(
                {
                    "goal_id": project.goal_id,
                    "project_id": project.id,
                    "title": project.title,
                    "status": project.status,
                    "theme": project.theme,
                    "course_version_id": project.course_version_id,
                    "stages": [
                        {
                            "id": s.id,
                            "stage_code": s.stage_code,
                            "title": s.title,
                            "status": s.status,
                            "order": s.order,
                        }
                        for s in stages
                    ],
                }
            )
        mastery = get_mastery_unit().projections.list_for_user(user_id)
        return {
            "schema_version": 1,
            "kind": "learningagent_user_export",
            "exported_at": utc_now().isoformat(),
            "storage_note": (
                "Process-local simulation (bytes + checksum + object_key). "
                "Not production object storage. Secrets/session tokens omitted."
            ),
            "user": {
                "user_id": user_id,
                "display_name": user.display_name if user else None,
                "email": user.email if user else None,
            },
            "profile": {
                "role": profile.role if profile else None,
                "custom_label": profile.custom_label if profile else None,
                "profile_version": profile.profile_version if profile else 0,
                "tech_basics": dict(profile.tech_basics) if profile else {},
                "preferences": dict(profile.preferences) if profile else {},
            }
            if profile
            else None,
            "goals": [
                {
                    "id": g.id,
                    "status": g.status.value
                    if hasattr(g.status, "value")
                    else str(g.status),
                    "raw_text": g.raw_text,
                    "course_version_id": g.course_version_id,
                    "created_at": g.created_at.isoformat() if g.created_at else None,
                    "updated_at": g.updated_at.isoformat() if g.updated_at else None,
                }
                for g in goals
            ],
            "practices": [
                {
                    "id": p.id,
                    "title": p.title,
                    "language": p.language,
                    "goal_id": p.goal_id,
                    "created_at": p.created_at.isoformat(),
                    "updated_at": p.updated_at.isoformat(),
                }
                for p in practices
            ],
            "badges": [
                {
                    "id": b.id,
                    "badge_code": b.badge_code,
                    "earned_at": b.earned_at.isoformat(),
                    "goal_id": b.goal_id,
                    "stage_id": b.stage_id,
                }
                for b in badges
            ],
            "projects": projects,
            "mastery_projection_summary": [
                {
                    "node_id": m.node_id,
                    "status": m.status,
                    "score": m.score,
                    "mastered": m.mastered,
                    "version": m.version,
                }
                for m in mastery
            ],
        }

    def _process_deletion(self, record: DataRequestRecord) -> DataRequestRecord:
        working = self._store.put(
            replace(record, status=STATUS_PROCESSING, updated_at=utc_now())
        )
        user_id = working.owner_user_id
        purged: list[str] = []
        try:
            # Capture thread ids before purge for checkpoint cleanup.
            threads = get_thread_store().list_for_owner(user_id)
            thread_ids = {t.id for t in threads}

            if get_goal_store().delete_for_user(user_id):
                purged.append("GoalStore")
            else:
                purged.append("GoalStore")  # covered even if empty

            get_profile_store().delete_for_user(user_id)
            purged.append("ProfileStore")

            get_practice_store().delete_for_user(user_id)
            purged.append("PracticeStore")

            get_badge_store().delete_for_user(user_id)
            purged.append("BadgeStore")

            get_evidence_store().delete_for_user(user_id)
            purged.append("EvidenceStore")

            unit = get_mastery_unit()
            unit.evidence.delete_for_user(user_id)
            unit.projections.delete_for_user(user_id)
            unit.review_items.delete_for_user(user_id)
            purged.append("MasteryProjectionUnit")

            get_project_store().delete_for_user(user_id)
            purged.append("ProjectStore")

            get_thread_store().delete_for_user(user_id)
            purged.append("ThreadStore")

            get_checkpoint_store().delete_for_thread_ids(thread_ids)
            purged.append("MemoryCheckpointStore")

            get_sandbox_quota_gate().delete_for_user(user_id)
            purged.append("SandboxQuotaGate")

            from app.core.jobs import get_job_store

            get_job_store().delete_for_user(user_id)
            purged.append("JobStore")

            from app.adapters.db.durable import delete_durable_for_user

            delete_durable_for_user(user_id)
            purged.append("DurableRecord")

            # Export objects for this user (prefix).
            self._store.objects.delete_prefix(f"exports/{user_id}/")
            purged.append("InMemoryObjectStore(exports)")

            get_user_store().anonymize(user_id)
            purged.append("UserStore(anonymize)")

            session_store = get_session_store()
            revoke_for_user = getattr(session_store, "revoke_for_user", None)
            if callable(revoke_for_user):
                revoke_for_user(user_id)
                purged.append("SessionStore(revoke_for_user)")
            else:
                purged.append("SessionStore(skipped_no_revoke_for_user)")

            # Keep freeze after completion so resurrected same user_id stays blocked.
            now = utc_now()
            proof = DeletionAuditProof(
                event=EVENT_DELETION_COMPLETED,
                request_id=working.id,
                subject_hash=hash_user_id(user_id),
                stores_purged=tuple(dict.fromkeys(purged)),
                completed_at=now,
                disclaimer=AUDIT_DISCLAIMER,
            )
            self._store.append_audit_proof(proof)
            outbox_event = {
                "event": EVENT_DELETION_COMPLETED,
                "request_id": working.id,
                "subject_hash": proof.subject_hash,
                "occurred_at": now.isoformat(),
                "committed": True,
                "published": True,
                # No payload原文 — proof only.
                "proof": proof.to_dict(),
            }
            self._store.append_outbox(outbox_event)

            return self._store.put(
                replace(
                    working,
                    status=STATUS_COMPLETED,
                    updated_at=now,
                    message=DELETION_PRODUCT_MESSAGE,
                    proof=proof.to_dict(),
                )
            )
        except Exception as exc:  # noqa: BLE001
            return self._store.put(
                replace(
                    working,
                    status=STATUS_FAILED,
                    updated_at=utc_now(),
                    error_code="DELETION_FAILED",
                    message=f"Deletion failed (process-local): {type(exc).__name__}",
                )
            )


_data_rights_service: DataRightsService | None = None


def get_data_rights_service() -> DataRightsService:
    global _data_rights_service
    if _data_rights_service is None:
        _data_rights_service = DataRightsService()
    return _data_rights_service


def reset_data_rights_service_for_tests(
    service: DataRightsService | None = None,
) -> DataRightsService:
    global _data_rights_service
    if service is not None:
        _data_rights_service = service
    else:
        _data_rights_service = DataRightsService()
    return _data_rights_service
