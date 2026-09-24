"""依赖 Job PostgreSQL UoW（IMP-9a）。

``DATABASE_URL`` + session factory 就绪时由 factory 选用；pytest／无 DB 仍走 Memory。

Claim：PostgreSQL 方言对 ``dependency_job`` 使用 ``FOR UPDATE SKIP LOCKED``；
SQLite／其他方言回退为普通 SELECT（测试骨架；生产须 PG）。
"""

from __future__ import annotations

from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session, sessionmaker

from app.modules.dependency_job.adapters.orm import CurriculumResourceRow, DependencyJobRow
from app.modules.dependency_job.ports import (
    CurriculumResourceRecord,
    DependencyJobRecord,
    DependencyJobUnitOfWork,
)


class PgDependencyJobStore:
    """每次 ``begin()`` 开独立 Session；``commit``／``rollback`` 闭合事务。"""

    def __init__(self, session_factory: sessionmaker[Session]) -> None:
        self._session_factory = session_factory

    def begin(self) -> DependencyJobUnitOfWork:
        return _PgUoW(self._session_factory())

    def begin_in_session(self, session: Session) -> DependencyJobUnitOfWork:
        """Join a caller-owned transaction shared with another module."""
        return _PgUoW(session, owns_session=False)

    def reset(self) -> None:
        """测试辅助：无进程内缓存可清；保留接口与 Memory 对齐。"""
        return None


class _PgUoW:
    def __init__(self, session: Session, *, owns_session: bool = True) -> None:
        self._session = session
        self._owns_session = owns_session
        self._closed = False

    def get_resource(self, resource_id: str) -> CurriculumResourceRecord | None:
        row = self._session.get(CurriculumResourceRow, resource_id)
        return _resource_from_row(row) if row is not None else None

    def save_resource(self, resource: CurriculumResourceRecord) -> None:
        row = self._session.get(CurriculumResourceRow, resource.resource_id)
        if row is None:
            row = CurriculumResourceRow(id=resource.resource_id)
            self._session.add(row)
        row.owner_user_id = resource.owner_user_id
        row.plan_version = resource.plan_version
        row.content_ref = resource.content_ref
        row.active_job_id = resource.active_job_id

    def get_job(self, job_id: str) -> DependencyJobRecord | None:
        row = self._session.get(DependencyJobRow, job_id)
        return _job_from_row(row) if row is not None else None

    def find_job_by_idempotency(
        self, *, owner_user_id: str, idempotency_key: str
    ) -> DependencyJobRecord | None:
        stmt = select(DependencyJobRow).where(
            DependencyJobRow.owner_user_id == owner_user_id,
            DependencyJobRow.idempotency_key == idempotency_key,
        )
        row = self._session.scalars(stmt).first()
        return _job_from_row(row) if row is not None else None

    def save_job(self, job: DependencyJobRecord) -> None:
        row = self._session.get(DependencyJobRow, job.job_id)
        if row is None:
            row = DependencyJobRow(id=job.job_id)
            self._session.add(row)
        row.task_type = job.task_type
        row.idempotency_key = job.idempotency_key
        row.owner_user_id = job.owner_user_id
        row.resource_id = job.resource_id
        row.input_snapshot_ref = job.input_snapshot_ref
        row.expected_resource_version = job.expected_resource_version
        row.concurrency_policy = job.concurrency_policy
        row.timeout_seconds = job.timeout_seconds
        row.attempt = job.attempt
        row.fencing_token = job.fencing_token
        row.payload_ref = job.payload_ref
        row.apply_status = job.apply_status
        row.failure_code = job.failure_code
        row.status = job.status
        row.model_output_ref = job.model_output_ref
        row.request_hash = job.request_hash
        row.input_payload = dict(job.input_payload)

    def list_queued_jobs(
        self, *, task_type: str | None = None, limit: int = 10
    ) -> list[DependencyJobRecord]:
        """Claim 用：PG 方言 ``FOR UPDATE SKIP LOCKED``；否则普通 SELECT。"""
        stmt = (
            select(DependencyJobRow)
            .where(DependencyJobRow.status == "queued")
            .order_by(DependencyJobRow.id.asc())
            .limit(limit)
        )
        if task_type is not None:
            stmt = stmt.where(DependencyJobRow.task_type == task_type)
        bind = self._session.get_bind()
        dialect = bind.dialect.name if bind is not None else ""
        if dialect == "postgresql":
            stmt = stmt.with_for_update(skip_locked=True)
        rows = list(self._session.scalars(stmt).all())
        return [_job_from_row(r) for r in rows]

    def commit(self) -> None:
        if self._closed:
            return
        if not self._owns_session:
            self._session.flush()
            return
        try:
            self._session.commit()
        except Exception:
            self._session.rollback()
            raise
        finally:
            self._session.close()
            self._closed = True

    def rollback(self) -> None:
        if self._closed:
            return
        if not self._owns_session:
            self._session.rollback()
            return
        self._session.rollback()
        self._session.close()
        self._closed = True

    def __del__(self) -> None:
        if self._owns_session and not self._closed:
            try:
                self.rollback()
            except Exception:
                pass


def _resource_from_row(row: CurriculumResourceRow) -> CurriculumResourceRecord:
    return CurriculumResourceRecord(
        resource_id=row.id,
        owner_user_id=row.owner_user_id,
        plan_version=int(row.plan_version),
        content_ref=row.content_ref,
        active_job_id=row.active_job_id,
    )


def _job_from_row(row: DependencyJobRow) -> DependencyJobRecord:
    return DependencyJobRecord(
        job_id=row.id,
        task_type=row.task_type,
        idempotency_key=row.idempotency_key,
        owner_user_id=row.owner_user_id,
        resource_id=row.resource_id,
        input_snapshot_ref=row.input_snapshot_ref,
        expected_resource_version=int(row.expected_resource_version),
        concurrency_policy=row.concurrency_policy,
        timeout_seconds=int(row.timeout_seconds),
        attempt=int(row.attempt),
        fencing_token=row.fencing_token,
        payload_ref=row.payload_ref,
        apply_status=row.apply_status,
        failure_code=row.failure_code,
        status=row.status,
        model_output_ref=row.model_output_ref,
        request_hash=row.request_hash,
        input_payload=dict(row.input_payload or {}),
    )


def resolve_dependency_job_store_factory(
    *,
    force_memory: bool = False,
) -> Any:
    """``DATABASE_URL`` + engine 就绪 → PG；否则 Memory。"""
    if force_memory:
        from app.modules.dependency_job.adapters.memory import get_memory_dependency_job_store

        return get_memory_dependency_job_store()

    from app.adapters.db.engine import get_session_factory
    from app.core.config import get_settings
    from app.modules.dependency_job.adapters.memory import get_memory_dependency_job_store

    settings = get_settings()
    factory = get_session_factory()
    if settings.database_url and factory is not None:
        return PgDependencyJobStore(factory)

    return get_memory_dependency_job_store()
