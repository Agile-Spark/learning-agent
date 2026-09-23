"""Classroom 领域规则（无 FastAPI / SQLAlchemy / LangGraph）。"""

from app.modules.classroom.domain.task_semantics import resolve_task_semantics

__all__ = ["resolve_task_semantics"]
