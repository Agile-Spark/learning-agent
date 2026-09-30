"""durable_record — process memory is not the product store.

Hydrates on startup when DATABASE_URL is set. Tests without a database stay
in memory (PERSISTENCE_STRICT=false).
"""

from __future__ import annotations

from contextvars import ContextVar
from datetime import datetime
from typing import Any

from sqlalchemy import delete, select

from app.adapters.db.engine import get_session_factory, session_scope
from app.adapters.db.models import DurableRecord, LearningGoal
from app.core.errors import AppError
from app.core.logging import get_logger

logger = get_logger("learningagent.durable")

_bound = False
_hydrating: ContextVar[bool] = ContextVar("durable_hydrating", default=False)


def _referenced_goal_ids(value: Any) -> set[str]:
    if isinstance(value, dict):
        found = (
            {value["goal_id"]}
            if isinstance(value.get("goal_id"), str) and value["goal_id"]
            else set()
        )
        for nested in value.values():
            found.update(_referenced_goal_ids(nested))
        return found
    if isinstance(value, list):
        nested_goal_ids: set[str] = set()
        for nested in value:
            nested_goal_ids.update(_referenced_goal_ids(nested))
        return nested_goal_ids
    return set()


def upsert_durable(
    *,
    kind: str,
    doc_id: str,
    owner_user_id: str,
    payload: dict[str, Any],
    content: bytes | None = None,
) -> None:
    factory = get_session_factory()
    if factory is None:
        return
    with session_scope() as session:
        for goal_id in sorted(_referenced_goal_ids(payload)):
            goal = session.scalar(
                select(LearningGoal)
                .where(LearningGoal.id == goal_id)
                .with_for_update()
                .execution_options(populate_existing=True)
            )
            if (
                goal is None
                or goal.owner_user_id != owner_user_id
                or goal.lifecycle_status != "active"
            ):
                raise AppError(
                    code="STALE_FENCING",
                    message="Goal write fence is no longer active",
                    status_code=409,
                )
        row = session.get(DurableRecord, {"kind": kind, "doc_id": doc_id})
        if row is None:
            session.add(
                DurableRecord(
                    kind=kind,
                    doc_id=doc_id,
                    owner_user_id=owner_user_id,
                    payload=payload,
                    content=content,
                )
            )
        else:
            row.owner_user_id = owner_user_id
            row.payload = payload
            row.content = content
            row.updated_at = datetime.now().astimezone()


def list_durable(
    kind: str | None = None,
) -> list[tuple[str, str, str, dict[str, Any], bytes | None]]:
    factory = get_session_factory()
    if factory is None:
        return []
    with session_scope() as session:
        stmt = select(DurableRecord)
        if kind is not None:
            stmt = stmt.where(DurableRecord.kind == kind)
        copied: list[tuple[str, str, str, dict[str, Any], bytes | None]] = []
        for row in session.scalars(stmt).all():
            copied.append(
                (
                    row.kind,
                    row.doc_id,
                    row.owner_user_id,
                    dict(row.payload or {}),
                    bytes(row.content) if row.content is not None else None,
                )
            )
        return copied


def delete_durable_for_user(user_id: str) -> int:
    factory = get_session_factory()
    if factory is None:
        return 0
    with session_scope() as session:
        result = session.execute(
            delete(DurableRecord).where(DurableRecord.owner_user_id == user_id)
        )
        return int(getattr(result, "rowcount", 0) or 0)


def bind_durable_records(*, database_url: str | None) -> None:
    """Load existing rows into memory stores, then write through on mutation."""
    global _bound
    if not database_url or get_session_factory() is None:
        _bound = False
        return
    if _bound:
        return
    _hydrate()
    _install_hooks()
    _bound = True


def reset_durable_binding_for_tests() -> None:
    global _bound
    _bound = False


def _hydrate() -> None:
    from app.adapters.db.durable_codec import apply_row

    token = _hydrating.set(True)
    try:
        for kind, _doc_id, _owner, payload, content in list_durable():
            try:
                apply_row(kind, payload, content)
            except Exception:
                logger.exception("durable_hydrate_skip", extra={"kind": kind})
    finally:
        _hydrating.reset(token)


def hydrate_owner_records(owner_user_id: str) -> None:
    """Load only the authenticated owner's legacy documents under their RLS scope."""
    if not _bound or get_session_factory() is None:
        return
    from app.adapters.db.durable_codec import apply_row

    token = _hydrating.set(True)
    try:
        for kind, _doc_id, owner, payload, content in list_durable():
            if owner == owner_user_id:
                apply_row(kind, payload, content)
    finally:
        _hydrating.reset(token)


def _install_hooks() -> None:
    from app.adapters.db.durable_codec import remember_result
    from app.core.badges import get_badge_store
    from app.core.data_rights import get_data_rights_store
    from app.core.evidence import get_evidence_store
    from app.core.jobs import get_job_store
    from app.core.mastery import get_mastery_unit
    from app.core.practice import get_practice_store
    from app.core.project import get_project_store

    def wrap(obj: object, name: str, kind: str) -> None:
        original = getattr(obj, name)
        if getattr(original, "_durable_wrapped", False):
            return

        def wrapped(*args: Any, **kwargs: Any) -> Any:
            result = original(*args, **kwargs)
            if not _hydrating.get():
                remember_result(kind, result, args, kwargs)
            return result

        wrapped._durable_wrapped = True  # type: ignore[attr-defined]
        setattr(obj, name, wrapped)

    practice = get_practice_store()
    wrap(practice, "put_session", "practice_session")
    wrap(practice, "put_snapshot", "practice_snapshot")
    wrap(practice, "put_run", "practice_run")

    unit = get_mastery_unit()
    wrap(unit.evidence, "append", "mastery_evidence")
    wrap(unit.projections, "upsert", "mastery_projection")

    wrap(get_evidence_store(), "put", "evidence")
    wrap(get_badge_store(), "put_if_absent", "badge")
    # PostgreSQL project adapter writes project/stage/outbox/idempotency in the
    # Goal row transaction; wrapping it would create an independent commit and
    # bypass the write fence.
    project_store = get_project_store()
    if not getattr(project_store, "durable_transactions", False):
        wrap(project_store, "put_project", "project")
        wrap(project_store, "put_stage", "project_stage")

    wrap(get_data_rights_store(), "put", "data_request")
    wrap(get_data_rights_store().objects, "put", "export_object")

    jobs = get_job_store()
    wrap(jobs, "enqueue_typed", "job")
    wrap(jobs, "complete", "job")
    wrap(jobs, "mark_running", "job")
    wrap(jobs, "lease_next", "job")
