"""依赖 Job 内存 UoW（pytest／无 ``DATABASE_URL``）。"""

from __future__ import annotations

import threading
from copy import deepcopy
from dataclasses import dataclass, field

from app.modules.dependency_job.ports import (
    CurriculumResourceRecord,
    DependencyJobRecord,
    DependencyJobUnitOfWork,
)


@dataclass
class _MemoryState:
    resources: dict[str, CurriculumResourceRecord] = field(default_factory=dict)
    jobs: dict[str, DependencyJobRecord] = field(default_factory=dict)
    idempotency: dict[tuple[str, str], str] = field(default_factory=dict)


class MemoryDependencyJobStore:
    def __init__(self) -> None:
        self._lock = threading.RLock()
        self._state = _MemoryState()

    def reset(self) -> None:
        with self._lock:
            self._state = _MemoryState()

    def begin(self) -> DependencyJobUnitOfWork:
        return _MemoryUoW(self)


class _MemoryUoW:
    def __init__(self, store: MemoryDependencyJobStore) -> None:
        self._store = store
        self._resources: dict[str, CurriculumResourceRecord] = {}
        self._jobs: dict[str, DependencyJobRecord] = {}
        self._idem: dict[tuple[str, str], str] = {}

    def get_resource(self, resource_id: str) -> CurriculumResourceRecord | None:
        if resource_id in self._resources:
            return deepcopy(self._resources[resource_id])
        with self._store._lock:
            row = self._store._state.resources.get(resource_id)
            return deepcopy(row) if row else None

    def save_resource(self, resource: CurriculumResourceRecord) -> None:
        self._resources[resource.resource_id] = deepcopy(resource)

    def get_job(self, job_id: str) -> DependencyJobRecord | None:
        if job_id in self._jobs:
            return deepcopy(self._jobs[job_id])
        with self._store._lock:
            row = self._store._state.jobs.get(job_id)
            return deepcopy(row) if row else None

    def find_job_by_idempotency(
        self, *, owner_user_id: str, idempotency_key: str
    ) -> DependencyJobRecord | None:
        key = (owner_user_id, idempotency_key)
        if key in self._idem:
            return self.get_job(self._idem[key])
        with self._store._lock:
            job_id = self._store._state.idempotency.get(key)
            if not job_id:
                return None
            row = self._store._state.jobs.get(job_id)
            return deepcopy(row) if row else None

    def save_job(self, job: DependencyJobRecord) -> None:
        self._jobs[job.job_id] = deepcopy(job)
        if job.idempotency_key:
            self._idem[(job.owner_user_id, job.idempotency_key)] = job.job_id

    def list_queued_jobs(
        self, *, task_type: str | None = None, limit: int = 10
    ) -> list[DependencyJobRecord]:
        with self._store._lock:
            queued = [
                deepcopy(j)
                for j in self._store._state.jobs.values()
                if j.status == "queued" and (task_type is None or j.task_type == task_type)
            ]
        for job in self._jobs.values():
            if job.status == "queued" and (task_type is None or job.task_type == task_type):
                queued = [j for j in queued if j.job_id != job.job_id] + [deepcopy(job)]
            else:
                queued = [j for j in queued if j.job_id != job.job_id]
        queued.sort(key=lambda j: j.job_id)
        return queued[:limit]

    def commit(self) -> None:
        with self._store._lock:
            for rid, resource in self._resources.items():
                self._store._state.resources[rid] = deepcopy(resource)
            for jid, job in self._jobs.items():
                self._store._state.jobs[jid] = deepcopy(job)
            for idem_key, job_id in self._idem.items():
                self._store._state.idempotency[idem_key] = job_id

    def rollback(self) -> None:
        self._resources.clear()
        self._jobs.clear()
        self._idem.clear()


_default_store: MemoryDependencyJobStore | None = None


def get_memory_dependency_job_store() -> MemoryDependencyJobStore:
    global _default_store
    if _default_store is None:
        _default_store = MemoryDependencyJobStore()
    return _default_store


def reset_memory_dependency_job_store() -> None:
    get_memory_dependency_job_store().reset()
