"""Classroom v2 持久化适配器：Memory（测）／PG（``DATABASE_URL``）。"""

from __future__ import annotations

from app.modules.classroom.adapters.memory import (
    MemoryClassroomV2Store,
    get_memory_classroom_v2_store,
    reset_memory_classroom_v2_store,
)
from app.modules.classroom.adapters.pg_uow import (
    PgClassroomV2Store,
    resolve_classroom_v2_store_factory,
)

__all__ = [
    "MemoryClassroomV2Store",
    "PgClassroomV2Store",
    "get_memory_classroom_v2_store",
    "reset_memory_classroom_v2_store",
    "resolve_classroom_v2_store_factory",
]
