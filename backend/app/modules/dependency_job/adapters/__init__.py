"""依赖 Job 持久化适配器：Memory（测）／PG（``DATABASE_URL``）。

PG 入口请直接 ``from ...adapters.pg_uow import ...``，避免经本包
``__init__`` 与 ``app.adapters.db.models`` 形成环形导入。
"""

from __future__ import annotations

from app.modules.dependency_job.adapters.fake_model import (
    FakeCurriculumModelAdapter,
    FakeDependencyModelAdapter,
    get_default_dependency_model,
)
from app.modules.dependency_job.adapters.memory import (
    MemoryDependencyJobStore,
    get_memory_dependency_job_store,
    reset_memory_dependency_job_store,
)

__all__ = [
    "FakeCurriculumModelAdapter",
    "FakeDependencyModelAdapter",
    "MemoryDependencyJobStore",
    "PgDependencyJobStore",
    "get_default_dependency_model",
    "get_memory_dependency_job_store",
    "reset_memory_dependency_job_store",
    "resolve_dependency_job_store_factory",
]


def __getattr__(name: str) -> object:
    if name in {"PgDependencyJobStore", "resolve_dependency_job_store_factory"}:
        from app.modules.dependency_job.adapters import pg_uow

        return getattr(pg_uow, name)
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")

