"""默认教学图适配器：对接 ``app.agents.classroom.ClassroomTeachGraph``。

灵枢图出口字段：``status``／``outcome``／``original_task_completed``。
本适配器只做归一化映射；Application／fencing 写路径不变。
"""

from __future__ import annotations

from typing import Any

from app.agents.classroom.checkpointer import is_async_postgres_checkpointer
from app.agents.classroom.graph import ClassroomTeachGraph, build_teach_graph
from app.modules.classroom.application.deletion_barrier import assert_v2_writes_allowed
from app.modules.classroom.ports.teach_graph import (
    TeachGraphPort,
    TeachGraphRequest,
    TeachGraphResult,
)


class SkeletonTeachGraphAdapter:
    """将 Agent 图出口映射为 ``TeachGraphResult``。

    - ``status=not_implemented`` → failed／GRAPH_NOT_READY（旧骨架兼容）
    - ``status=succeeded|failed`` + outcome（灵枢现行约定）
    - 生产 AsyncSaver：``ainvoke``／``arun_turn``；sync ``invoke`` 拒假绿
    """

    def __init__(self, agent: ClassroomTeachGraph | None = None) -> None:
        self._agent = agent or build_teach_graph()

    def _prepare_fixed(self, request: TeachGraphRequest) -> dict[str, Any]:
        fixed = dict(request.fixed_input)
        fixed.setdefault("run_id", request.run_id)
        fixed.setdefault("task_semantics", request.task_semantics)
        owner = fixed.get("owner_user_id")
        if isinstance(owner, str) and owner.strip():
            # IMP-13d：调图／checkpoint 写前冻检（适配层 + 图内双闸）
            assert_v2_writes_allowed(owner.strip(), surface="checkpoint")
        return fixed

    def invoke(self, request: TeachGraphRequest) -> TeachGraphResult:
        if is_async_postgres_checkpointer(getattr(self._agent, "_checkpointer", None)):
            raise RuntimeError(
                "IMP-14: AsyncPostgresSaver requires Port.ainvoke; "
                "refuse sync invoke fake-green"
            )
        raw: dict[str, Any] = self._agent.run_turn(
            grant=request.grant,
            fixed_input=self._prepare_fixed(request),
        )
        return map_graph_raw_to_result(raw, task_semantics=request.task_semantics)

    async def ainvoke(self, request: TeachGraphRequest) -> TeachGraphResult:
        raw: dict[str, Any] = await self._agent.arun_turn(
            grant=request.grant,
            fixed_input=self._prepare_fixed(request),
        )
        return map_graph_raw_to_result(raw, task_semantics=request.task_semantics)


def map_graph_raw_to_result(
    raw: dict[str, Any],
    *,
    task_semantics: str | None = None,
) -> TeachGraphResult:
    """纯函数：图 dict → TeachGraphResult（单测可直接桩 raw）。"""
    status = str(raw.get("status") or "")
    if status == "not_implemented":
        return TeachGraphResult(
            terminal_status="failed",
            outcome="failed",
            original_task_completed=False,
            event_type="run.failed",
            notice_code="GRAPH_NOT_READY",
            message=str(raw.get("reason") or "teach_graph_not_ready"),
            extras={"raw_status": status, "task_semantics": task_semantics},
        )

    terminal = status
    if terminal not in ("succeeded", "failed"):
        terminal = str(raw.get("terminal_status") or raw.get("run_status") or "failed")
    if terminal not in ("succeeded", "failed"):
        terminal = "failed"

    outcome = str(raw.get("outcome") or ("failed" if terminal == "failed" else "completed"))
    if outcome not in ("completed", "limited", "failed", "cancelled"):
        outcome = "failed"

    completed = bool(raw.get("original_task_completed", False))
    # R9：限制帮助不得宣称 original_task_completed=true
    if outcome == "limited":
        completed = False

    event_type = "run.completed" if terminal == "succeeded" else "run.failed"
    return TeachGraphResult(
        terminal_status=terminal,  # type: ignore[arg-type]
        outcome=outcome,  # type: ignore[arg-type]
        original_task_completed=completed,
        event_type=event_type,  # type: ignore[arg-type]
        notice_code=raw.get("notice_code"),
        message=raw.get("message"),
        extras={
            "response_mode": raw.get("response_mode"),
            "committed_parts": raw.get("committed_parts") or [],
            "guard_rejected": raw.get("guard_rejected") or [],
            "route_trace": raw.get("route_trace") or [],
        },
    )


def get_default_teach_graph() -> TeachGraphPort:
    return SkeletonTeachGraphAdapter()
