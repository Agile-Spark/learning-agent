"""Classroom 教学图 — 官方 LangGraph ``StateGraph``（IMP-12）。

拓扑：policy → help → plan → gate → (observe?) → reply → guard → commit

``task_semantics`` 仅消费 Run 固定输入，禁止模型改写。
图不直写权威 journal／DB；出口经 Application／fencing 落库。
"""

from __future__ import annotations

from typing import Any, cast
from uuid import uuid4

from langchain_core.runnables import RunnableConfig
from langgraph.checkpoint.memory import MemorySaver
from langgraph.graph import END, START, StateGraph
from langgraph.graph.state import CompiledStateGraph

from app.agents.classroom.checkpointer import (
    assert_checkpoint_writes_allowed,
    checkpoint_thread_id,
    is_async_postgres_checkpointer,
)
from app.agents.classroom.guard import assert_no_illegal_committed
from app.agents.classroom.nodes import (
    commit_node,
    gate_node,
    guard_node,
    help_node,
    observe_node,
    plan_node,
    policy_node,
    reply_node,
    route_after_gate,
)
from app.agents.classroom.state import TeachingGraphState
from app.agents.classroom.types import PlanProposal, TaskSemantics

_VALID_SEMANTICS: frozenset[str] = frozenset(
    {"explain_execution", "general_tutor", "explicit_help"}
)


def compile_teach_graph(
    *,
    checkpointer: Any | None = None,
) -> CompiledStateGraph[TeachingGraphState, None, TeachingGraphState, TeachingGraphState]:
    """编译官方教学主图。

    默认无 checkpointer（单次 invoke 不需 thread_id）。
    单测／Fake 可传入 ``MemorySaver()``；生产 ``AsyncPostgresSaver`` 见
    ``app.agents.classroom.checkpointer``（IMP-14；worker 经 ``ainvoke`` 注入）。
    """
    builder: StateGraph[TeachingGraphState, None, TeachingGraphState, TeachingGraphState] = (
        StateGraph(TeachingGraphState)
    )
    builder.add_node("policy", policy_node)
    builder.add_node("help", help_node)
    builder.add_node("plan", plan_node)
    builder.add_node("gate", gate_node)
    builder.add_node("observe", observe_node)
    builder.add_node("reply", reply_node)
    builder.add_node("guard", guard_node)
    builder.add_node("commit", commit_node)

    builder.add_edge(START, "policy")
    builder.add_edge("policy", "help")
    builder.add_edge("help", "plan")
    builder.add_edge("plan", "gate")
    builder.add_conditional_edges(
        "gate",
        route_after_gate,
        {"observe": "observe", "reply": "reply"},
    )
    builder.add_edge("observe", "reply")
    builder.add_edge("reply", "guard")
    builder.add_edge("guard", "commit")
    builder.add_edge("commit", END)

    if checkpointer is None:
        return builder.compile()
    return builder.compile(checkpointer=checkpointer)


class ClassroomTeachGraph:
    """可调用教学图入口（无模型钥；Fake／Recorded 友好）。

    - Memory／sync Saver：``invoke``／``run_turn``
    - 生产 ``AsyncPostgresSaver``：必须 ``ainvoke``／``arun_turn``（IMP-14）
    """

    def __init__(
        self,
        *,
        checkpointer: Any | None = None,
        use_memory_checkpointer: bool = True,
    ) -> None:
        # 单测／Fake 默认 MemorySaver；生产 AsyncPostgres 由 agent_worker 显式注入
        if checkpointer is None and use_memory_checkpointer:
            checkpointer = MemorySaver()
        self._checkpointer = checkpointer
        self._compiled = compile_teach_graph(checkpointer=checkpointer)

    def _prepare(
        self, state: TeachingGraphState
    ) -> tuple[TeachingGraphState, RunnableConfig | None]:
        semantics = state.get("task_semantics")
        if semantics not in _VALID_SEMANTICS:
            raise ValueError(
                "task_semantics must be Run fixed input "
                f"(explain_execution|general_tutor|explicit_help); got {semantics!r}"
            )

        # IMP-13d：checkpoint 写前冻检（与业务 journal 非同事务；先检再写）
        owner = state.get("owner_user_id")
        if isinstance(owner, str) and owner.strip():
            assert_checkpoint_writes_allowed(owner.strip())

        initial: TeachingGraphState = {
            **state,
            "route_trace": list(state.get("route_trace") or []),
            "action_receipts": list(state.get("action_receipts") or []),
            "observations": list(state.get("observations") or []),
            "fake_side_effects": list(state.get("fake_side_effects") or []),
        }

        config: RunnableConfig | None = None
        if self._checkpointer is not None:
            run_id = str(initial.get("run_id") or uuid4())
            if isinstance(owner, str) and owner.strip():
                thread_id = checkpoint_thread_id(
                    owner_user_id=owner.strip(),
                    run_id=run_id,
                )
            else:
                thread_id = run_id
            config = {"configurable": {"thread_id": thread_id}}
        return initial, config

    @staticmethod
    def _after_invoke(raw: Any) -> TeachingGraphState:
        current = cast(TeachingGraphState, dict(raw))
        assert_no_illegal_committed(
            committed=list(current.get("committed_parts") or []),
            authorized_source_refs=frozenset(current.get("authorized_source_refs") or []),
            missing_task_refs=frozenset(current.get("missing_task_refs") or []),
            response_mode=current.get("response_mode"),
            action_receipts=list(current.get("action_receipts") or []),
        )
        return current

    def invoke(self, state: TeachingGraphState) -> TeachingGraphState:
        if is_async_postgres_checkpointer(self._checkpointer):
            raise RuntimeError(
                "IMP-14: AsyncPostgresSaver requires ainvoke; refuse sync invoke fake-green"
            )
        initial, config = self._prepare(state)
        # IMP-17b／DRILL-F11：load／恢复后、invoke 前拒不兼容（禁静默新图解旧 State）。
        # ≠ ckpt_write（权威后写失败／F1-c）。
        from app.core.drill_fault import raise_if_ckpt_incompat_fault

        raise_if_ckpt_incompat_fault(
            run_id=str(initial.get("run_id") or "") or None,
            graph_version="teach_graph_v1",
        )
        raw = self._compiled.invoke(initial, config=config)
        return self._after_invoke(raw)

    async def ainvoke(self, state: TeachingGraphState) -> TeachingGraphState:
        """生产／AsyncSaver 路径；Memory 亦可走此入口。"""
        initial, config = self._prepare(state)
        from app.core.drill_fault import raise_if_ckpt_incompat_fault

        raise_if_ckpt_incompat_fault(
            run_id=str(initial.get("run_id") or "") or None,
            graph_version="teach_graph_v1",
        )
        raw = await self._compiled.ainvoke(initial, config=config)
        return self._after_invoke(raw)

    @staticmethod
    def _fixed_input_to_state(fixed_input: dict[str, Any]) -> TeachingGraphState:
        semantics = fixed_input.get("task_semantics")
        if semantics not in _VALID_SEMANTICS:
            raise ValueError(
                "fixed_input.task_semantics required from accept_run; "
                "must not be inferred from prompt alone"
            )

        initial: TeachingGraphState = {
            "run_id": str(fixed_input.get("run_id") or "run_unknown"),
            "task_semantics": cast(TaskSemantics, semantics),
            "dependency_resolution": list(fixed_input.get("dependency_resolution") or []),
            "authorized_source_refs": list(fixed_input.get("authorized_source_refs") or []),
        }
        owner = fixed_input.get("owner_user_id")
        if isinstance(owner, str) and owner.strip():
            initial["owner_user_id"] = owner.strip()
        if "fake_candidate_parts" in fixed_input:
            initial["fake_candidate_parts"] = list(fixed_input["fake_candidate_parts"])
        if "model_candidate_parts" in fixed_input:
            initial["model_candidate_parts"] = list(fixed_input["model_candidate_parts"])
        if "fake_plan" in fixed_input:
            initial["fake_plan"] = cast(PlanProposal, dict(fixed_input["fake_plan"]))
        if "fake_observation" in fixed_input:
            initial["fake_observation"] = dict(fixed_input["fake_observation"])
        if "fake_tool_side_effect" in fixed_input:
            initial["fake_tool_side_effect"] = dict(fixed_input["fake_tool_side_effect"])
        if "allowed_tools" in fixed_input:
            initial["allowed_tools"] = list(fixed_input["allowed_tools"])
        return initial

    @staticmethod
    def _result_dict(result: TeachingGraphState) -> dict[str, Any]:
        return {
            "status": result.get("status"),
            "outcome": result.get("outcome"),
            "original_task_completed": result.get("original_task_completed"),
            "response_mode": result.get("response_mode"),
            "task_semantics": result.get("task_semantics"),
            "committed_parts": result.get("committed_parts") or [],
            "guard_rejected": result.get("guard_rejected") or [],
            "guard_reasons": result.get("guard_reasons") or [],
            "action_receipts": result.get("action_receipts") or [],
            "observations": result.get("observations") or [],
            "fake_side_effects": result.get("fake_side_effects") or [],
            "help_receipt": result.get("help_receipt"),
            "route_trace": result.get("route_trace") or [],
            "missing_task_refs": result.get("missing_task_refs") or [],
        }

    def run_turn(
        self,
        *,
        grant: Any = None,
        fixed_input: dict[str, Any],
    ) -> dict[str, Any]:
        """Worker／测试统一入口（sync）：从 Run 固定输入装配 State 并执行。

        ``grant`` 预留 ExecutionGrant；本切片不依赖其副作用。
        AsyncPostgresSaver 须改用 ``arun_turn``。
        """
        _ = grant
        return self._result_dict(self.invoke(self._fixed_input_to_state(fixed_input)))

    async def arun_turn(
        self,
        *,
        grant: Any = None,
        fixed_input: dict[str, Any],
    ) -> dict[str, Any]:
        """生产路径：async 调图（AsyncPostgresSaver／Memory 均可）。"""
        _ = grant
        return self._result_dict(await self.ainvoke(self._fixed_input_to_state(fixed_input)))


# 兼容旧骨架名
ClassroomAgentSkeleton = ClassroomTeachGraph


def build_teach_graph() -> ClassroomTeachGraph:
    return ClassroomTeachGraph()


def require_task_semantics(value: object) -> TaskSemantics:
    if value not in _VALID_SEMANTICS:
        raise ValueError(f"invalid task_semantics: {value!r}")
    return value  # type: ignore[return-value]


def graph() -> CompiledStateGraph[
    TeachingGraphState, None, TeachingGraphState, TeachingGraphState
]:
    """LangGraph CLI / Studio 入口（根目录 ``langgraph.json`` → ``graphs.agent``）。

    返回带 ``MemorySaver`` 的编译图，供 ``langgraph dev`` 本地调试；
    生产 worker 仍用 ``ClassroomTeachGraph`` + Postgres checkpointer，不经此工厂。
    """
    return compile_teach_graph(checkpointer=MemorySaver())
