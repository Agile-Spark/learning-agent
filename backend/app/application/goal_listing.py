"""Owner-bound stable Goal list snapshots (MVP-5.9 ADR-5).

The durable snapshot fixes membership/order, while each page reads fresh goals.
Capacity admission and eviction are serialized in one database transaction.
"""

from __future__ import annotations

import base64
import binascii
import hashlib
import hmac
import json
import secrets
import threading
import time
from typing import Any

from sqlalchemy import delete, select, text

from app.adapters.db.engine import get_session_factory
from app.adapters.db.models import DurableRecord
from app.core.config import get_settings
from app.core.errors import AppError
from app.domain.goal.models import GoalEntity

_KIND = "goal_list_snapshot"
_lock = threading.Lock()
_snapshots: dict[str, dict[str, Any]] = {}


def _expired() -> AppError:
    return AppError(code="CURSOR_EXPIRED", message="Reload the goal list", status_code=410)


def _encode(sid: str, ordinal: int, snap: dict[str, Any]) -> str:
    raw = json.dumps(
        {"s": sid, "o": ordinal, "e": snap["expires_at"]}, separators=(",", ":")
    ).encode()
    signature = hmac.new(bytes.fromhex(snap["secret"]), raw, hashlib.sha256).hexdigest()
    return base64.urlsafe_b64encode(raw).decode().rstrip("=") + "." + signature


def _decode(cursor: str) -> tuple[str, int, bytes, str]:
    try:
        encoded, signature = cursor.split(".")
        raw = base64.b64decode(encoded + "=" * (-len(encoded) % 4), altchars=b"-_", validate=True)
        data = json.loads(raw)
        if not isinstance(data["s"], str) or type(data["o"]) is not int or data["o"] < 0:
            raise ValueError
        if type(data["e"]) not in {int, float} or data["e"] <= time.time():
            raise ValueError
        return data["s"], data["o"], raw, signature
    except (ValueError, KeyError, TypeError, binascii.Error, UnicodeError):
        raise _expired() from None


def _progress(goal: GoalEntity) -> int:
    # Shared fact projection replaces the legacy path-index estimate as T5 lands.
    try:
        from app.application.learning_service import goal_progress_percent
    except ImportError:
        return 0
    return goal_progress_percent(goal)


def page(
    goals: list[GoalEntity],
    *,
    owner: str,
    status: str | None,
    sort: str,
    limit: int,
    cursor: str | None,
) -> tuple[list[GoalEntity], str | None]:
    settings = get_settings()
    if sort not in {"updated_at", "created_at", "progress"}:
        raise AppError(code="VALIDATION_ERROR", message="Unsupported goal sort", status_code=400)
    if not 1 <= limit <= 50:
        raise AppError(
            code="VALIDATION_ERROR", message="Limit must be between 1 and 50", status_code=400
        )
    now = time.time()
    decoded = _decode(cursor) if cursor else None
    factory = get_session_factory()

    def resolve(
        existing: dict[str, dict[str, Any]],
        *,
        global_usage: int | None = None,
    ) -> tuple[str, dict[str, Any], int]:
        if decoded:
            sid, ordinal, raw, signature = decoded
            snap = existing.get(sid)
            if (
                snap is None
                or snap["owner"] != owner
                or snap["status"] != status
                or snap["sort"] != sort
                or snap["expires_at"] <= now
            ):
                raise _expired()
            expected = hmac.new(bytes.fromhex(snap["secret"]), raw, hashlib.sha256).hexdigest()
            if not hmac.compare_digest(expected, signature) or ordinal >= len(snap["ids"]):
                raise _expired()
            return sid, snap, ordinal
        filtered = [g for g in goals if status is None or g.goal_phase.value == status]
        filtered.sort(key=lambda g: g.id)
        filtered.sort(
            key=(lambda g: _progress(g)) if sort == "progress" else (lambda g: getattr(g, sort)),
            reverse=True,
        )
        ids = [g.id for g in filtered]
        sid = secrets.token_urlsafe(24)
        snap = {
            "owner": owner,
            "status": status,
            "sort": sort,
            "ids": ids,
            "created_at": now,
            "expires_at": now + settings.goal_snapshot_ttl_seconds,
            "secret": secrets.token_hex(32),
        }
        size = len(json.dumps(snap).encode())
        snap["bytes"] = size
        if len(ids) > settings.goal_snapshot_row_limit or size > settings.goal_snapshot_bytes_limit:
            raise AppError(
                code="SNAPSHOT_CAPACITY_EXCEEDED",
                message="Goal list exceeds snapshot capacity",
                status_code=429,
                details={"retry_after_seconds": settings.goal_snapshot_ttl_seconds},
            )
        owned = sorted(
            (k for k, v in existing.items() if v["owner"] == owner),
            key=lambda k: existing[k]["created_at"],
        )
        removed_bytes = 0
        for old in owned[: max(0, len(owned) - settings.goal_snapshot_owner_limit + 1)]:
            removed_bytes += int(existing[old].get("bytes", 0))
            del existing[old]
        total = sum(v.get("bytes", 0) for v in existing.values())
        # PostgreSQL RLS hides other owners' rows.  The SECURITY DEFINER
        # function returns only the aggregate byte count, preserving the
        # global admission decision without exposing another owner's payload.
        if global_usage is not None:
            total = max(total, global_usage - removed_bytes)
        if total + size > settings.goal_snapshot_global_bytes_limit:
            raise AppError(
                code="SNAPSHOT_CAPACITY_EXCEEDED",
                message="Snapshot capacity is busy",
                status_code=429,
                details={"retry_after_seconds": 60},
            )
        existing[sid] = snap
        return sid, snap, 0

    if factory is not None:
        with factory.begin() as session:
            postgres = session.get_bind().dialect.name == "postgresql"
            if postgres:
                session.execute(text("SELECT pg_advisory_xact_lock(595901)"))
            rows = session.scalars(
                select(DurableRecord).where(
                    DurableRecord.kind == _KIND
                ).with_for_update()
            ).all()
            valid = {r.doc_id: dict(r.payload) for r in rows if r.payload["expires_at"] > now}
            global_usage = None
            if not cursor and postgres:
                global_usage = int(
                    session.scalar(text("SELECT goal_snapshot_global_usage()")) or 0
                )
            sid, snap, ordinal = resolve(valid, global_usage=global_usage)
            # Cleanup is bounded; expired snapshots still fail closed before removal.
            removable = [r.doc_id for r in rows if r.doc_id not in valid][:1000]
            if removable:
                session.execute(
                    delete(DurableRecord).where(
                        DurableRecord.kind == _KIND, DurableRecord.doc_id.in_(removable)
                    )
                )
            if not cursor:
                session.add(
                    DurableRecord(kind=_KIND, doc_id=sid, owner_user_id=owner, payload=snap)
                )
    else:
        with _lock:
            for old in [k for k, v in _snapshots.items() if v["expires_at"] <= now][:1000]:
                del _snapshots[old]
            sid, snap, ordinal = resolve(_snapshots)
    by_id = {g.id: g for g in goals if g.owner_user_id == owner}
    page_ids = snap["ids"][ordinal : ordinal + limit]
    selected = [by_id[i] for i in page_ids if i in by_id]
    next_ordinal = ordinal + len(page_ids)
    next_cursor = _encode(sid, next_ordinal, snap) if next_ordinal < len(snap["ids"]) else None
    return selected, next_cursor
