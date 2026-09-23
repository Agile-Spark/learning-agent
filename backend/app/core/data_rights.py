"""In-process data-rights (export / deletion) store — T8.1 MVP.

Honest boundary: process-local only. No real PG / object storage / backup purge.
Product copy: main-system terminal state target 72h; backups/vendor copies are
not claimed to clear instantly (北辰 + 03 §6).
"""

from __future__ import annotations

import hashlib
import secrets
import threading
import time
from dataclasses import dataclass, field, replace
from datetime import UTC, datetime
from typing import Any, Literal

from app.core.errors import AppError

KIND_EXPORT = "export"
KIND_DELETION = "deletion"
DataRequestKind = Literal["export", "deletion"]

STATUS_QUEUED = "queued"
STATUS_PROCESSING = "processing"
STATUS_COMPLETED = "completed"
STATUS_FAILED = "failed"
STATUS_CANCELLED = "cancelled"

TERMINAL_STATUSES = frozenset(
    {STATUS_COMPLETED, STATUS_FAILED, STATUS_CANCELLED}
)

EVENT_DELETION_COMPLETED = "deletion.completed"

IDEMPOTENCY_TTL_SECONDS = 24 * 60 * 60

DELETION_CONFIRM_TOKEN = "DELETE"

# Product-facing copy (honest MVP + 72h SLA; no instant backup claim).
DELETION_PRODUCT_MESSAGE = (
    "Deletion request accepted (process-local simulation). "
    "Main system usually reaches a terminal state within 72h (product SLA). "
    "Backups and vendor copies are not cleared instantly."
)
EXPORT_PRODUCT_MESSAGE = (
    "Export package stored in-process only (bytes + checksum + object_key). "
    "Not production object storage. Download requires an authenticated session; "
    "short TTL applies; no long-lived token is embedded in the URL."
)


def utc_now() -> datetime:
    return datetime.now(UTC)


def new_data_request_id() -> str:
    return f"dr_{secrets.token_urlsafe(12)}"


def new_object_key(*, user_id: str, request_id: str) -> str:
    return f"exports/{user_id}/{request_id}.json"


def hash_user_id(user_id: str) -> str:
    """Non-reversible subject marker for audit proofs (no raw user_id)."""
    return hashlib.sha256(user_id.encode("utf-8")).hexdigest()[:16]


@dataclass
class DataRequestIdempotencyRecord:
    owner_user_id: str
    key: str
    request_hash: str
    route: str
    request_id: str
    response_status: int
    response_body: dict[str, Any]
    created_at: float = field(default_factory=time.time)


@dataclass
class StoredObject:
    """Process-local object storage simulation."""

    object_key: str
    content: bytes
    checksum_sha256: str
    content_type: str = "application/json"
    created_at: datetime = field(default_factory=utc_now)


@dataclass
class DeletionAuditProof:
    """Minimal audit proof — no payload原文 / secrets."""

    event: str
    request_id: str
    subject_hash: str
    stores_purged: tuple[str, ...]
    completed_at: datetime
    disclaimer: str

    def to_dict(self) -> dict[str, Any]:
        return {
            "event": self.event,
            "request_id": self.request_id,
            "subject_hash": self.subject_hash,
            "stores_purged": list(self.stores_purged),
            "completed_at": self.completed_at.isoformat(),
            "disclaimer": self.disclaimer,
        }


@dataclass
class DataRequestRecord:
    id: str
    owner_user_id: str
    kind: str
    status: str
    created_at: datetime = field(default_factory=utc_now)
    updated_at: datetime = field(default_factory=utc_now)
    message: str | None = None
    object_key: str | None = None
    checksum_sha256: str | None = None
    download_expires_at: datetime | None = None
    error_code: str | None = None
    proof: dict[str, Any] | None = None

    def to_public_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "kind": self.kind,
            "status": self.status,
            "created_at": self.created_at,
            "updated_at": self.updated_at,
            "message": self.message,
            "download_available": bool(
                self.kind == KIND_EXPORT
                and self.status == STATUS_COMPLETED
                and self.object_key
                and self.download_expires_at
                and self.download_expires_at > utc_now()
            ),
            "download_expires_at": self.download_expires_at,
            "storage_mode": "process_local_simulation",
        }


class InMemoryObjectStore:
    """Process-local bytes store (checksum + object_key). Not S3."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._objects: dict[str, StoredObject] = {}

    def put(
        self,
        *,
        object_key: str,
        content: bytes,
        content_type: str = "application/json",
    ) -> StoredObject:
        checksum = hashlib.sha256(content).hexdigest()
        stored = StoredObject(
            object_key=object_key,
            content=content,
            checksum_sha256=checksum,
            content_type=content_type,
        )
        with self._lock:
            self._objects[object_key] = stored
        return replace(stored, content=content)

    def get(self, object_key: str) -> StoredObject | None:
        with self._lock:
            item = self._objects.get(object_key)
            if item is None:
                return None
            return replace(item, content=item.content)

    def delete(self, object_key: str) -> None:
        with self._lock:
            self._objects.pop(object_key, None)

    def delete_prefix(self, prefix: str) -> int:
        with self._lock:
            keys = [k for k in self._objects if k.startswith(prefix)]
            for k in keys:
                del self._objects[k]
            return len(keys)

    def clear(self) -> None:
        with self._lock:
            self._objects.clear()


class DataRequestStore:
    """Process-local data_request + freeze + outbox + idempotency."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._requests: dict[str, DataRequestRecord] = {}
        self._by_user_kind: dict[tuple[str, str], list[str]] = {}
        self._deletion_frozen: set[str] = set()
        self._idempotency: dict[tuple[str, str], DataRequestIdempotencyRecord] = {}
        self._outbox: list[dict[str, Any]] = []
        self._audit_proofs: list[DeletionAuditProof] = []
        self.objects = InMemoryObjectStore()

    def put(self, record: DataRequestRecord) -> DataRequestRecord:
        with self._lock:
            stored = replace(
                record,
                proof=dict(record.proof) if record.proof else None,
            )
            self._requests[record.id] = stored
            bucket = self._by_user_kind.setdefault(
                (record.owner_user_id, record.kind), []
            )
            if record.id not in bucket:
                bucket.append(record.id)
            return replace(
                stored,
                proof=dict(stored.proof) if stored.proof else None,
            )

    def get(self, request_id: str) -> DataRequestRecord | None:
        with self._lock:
            item = self._requests.get(request_id)
            if item is None:
                return None
            return replace(
                item,
                proof=dict(item.proof) if item.proof else None,
            )

    def list_for_user(
        self, user_id: str, *, kind: str | None = None
    ) -> list[DataRequestRecord]:
        with self._lock:
            out: list[DataRequestRecord] = []
            for rec in self._requests.values():
                if rec.owner_user_id != user_id:
                    continue
                if kind is not None and rec.kind != kind:
                    continue
                out.append(
                    replace(rec, proof=dict(rec.proof) if rec.proof else None)
                )
            out.sort(key=lambda r: r.created_at, reverse=True)
            return out

    def mark_deletion_frozen(self, user_id: str) -> None:
        with self._lock:
            self._deletion_frozen.add(user_id)

    def clear_deletion_frozen(self, user_id: str) -> None:
        with self._lock:
            self._deletion_frozen.discard(user_id)

    def is_deletion_in_progress(self, user_id: str) -> bool:
        with self._lock:
            return user_id in self._deletion_frozen

    def get_idempotency(
        self, owner_user_id: str, key: str
    ) -> DataRequestIdempotencyRecord | None:
        with self._lock:
            self._purge_idempotency_locked()
            rec = self._idempotency.get((owner_user_id, key))
            if rec is None:
                return None
            return DataRequestIdempotencyRecord(
                owner_user_id=rec.owner_user_id,
                key=rec.key,
                request_hash=rec.request_hash,
                route=rec.route,
                request_id=rec.request_id,
                response_status=rec.response_status,
                response_body=dict(rec.response_body),
                created_at=rec.created_at,
            )

    def put_idempotency(
        self, record: DataRequestIdempotencyRecord
    ) -> DataRequestIdempotencyRecord:
        with self._lock:
            self._purge_idempotency_locked()
            stored = DataRequestIdempotencyRecord(
                owner_user_id=record.owner_user_id,
                key=record.key,
                request_hash=record.request_hash,
                route=record.route,
                request_id=record.request_id,
                response_status=record.response_status,
                response_body=dict(record.response_body),
                created_at=record.created_at,
            )
            self._idempotency[(record.owner_user_id, record.key)] = stored
            return DataRequestIdempotencyRecord(
                owner_user_id=stored.owner_user_id,
                key=stored.key,
                request_hash=stored.request_hash,
                route=stored.route,
                request_id=stored.request_id,
                response_status=stored.response_status,
                response_body=dict(stored.response_body),
                created_at=stored.created_at,
            )

    def append_outbox(self, event: dict[str, Any]) -> dict[str, Any]:
        with self._lock:
            stored = dict(event)
            self._outbox.append(stored)
            return dict(stored)

    def list_outbox(self) -> list[dict[str, Any]]:
        with self._lock:
            return [dict(e) for e in self._outbox]

    def append_audit_proof(self, proof: DeletionAuditProof) -> DeletionAuditProof:
        with self._lock:
            self._audit_proofs.append(proof)
            return DeletionAuditProof(
                event=proof.event,
                request_id=proof.request_id,
                subject_hash=proof.subject_hash,
                stores_purged=proof.stores_purged,
                completed_at=proof.completed_at,
                disclaimer=proof.disclaimer,
            )

    def list_audit_proofs(self) -> list[DeletionAuditProof]:
        with self._lock:
            return list(self._audit_proofs)

    def _purge_idempotency_locked(self) -> None:
        now = time.time()
        expired = [
            k
            for k, v in self._idempotency.items()
            if now - v.created_at > IDEMPOTENCY_TTL_SECONDS
        ]
        for k in expired:
            del self._idempotency[k]

    def clear(self) -> None:
        with self._lock:
            self._requests.clear()
            self._by_user_kind.clear()
            self._deletion_frozen.clear()
            self._idempotency.clear()
            self._outbox.clear()
            self._audit_proofs.clear()
        self.objects.clear()


_data_rights_store = DataRequestStore()


def get_data_rights_store() -> DataRequestStore:
    return _data_rights_store


def reset_data_rights_store_for_tests(
    store: DataRequestStore | None = None,
) -> DataRequestStore:
    global _data_rights_store
    if store is not None:
        _data_rights_store = store
    else:
        _data_rights_store.clear()
    return _data_rights_store


def assert_user_writes_allowed(
    user_id: str,
    *,
    surface: str | None = None,
) -> None:
    """Freeze learner write paths while deletion is in progress.

    Optional ``surface`` (journal／run／checkpoint／…) aligns details with
    F6 Fake barrier for MAP-12／D-03 pairing; does not change gate logic.
    """
    if get_data_rights_store().is_deletion_in_progress(user_id):
        details: dict[str, Any] = {"code": "DELETION_IN_PROGRESS"}
        if surface is not None:
            details["surface"] = surface
        raise AppError(
            code="DELETION_IN_PROGRESS",
            message=(
                "Account deletion is in progress; writes are frozen "
                "(DELETION_IN_PROGRESS)"
                + (f" (surface={surface})" if surface else "")
            ),
            status_code=409,
            details=details,
        )
