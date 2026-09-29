"""agent_worker 教学图装配（IMP-13c／IMP-14）：Postgres checkpointer 仅此进程注入。

API 进程禁止调用本模块装配生产 checkpointer／持模型钥（L1）。
配置缺省时：仅 local／development／dev／test 回退 Memory，并打 warning。

有 ``LANGGRAPH_DATABASE_URL`` 时默认 ``AsyncPostgresSaver``（粘滞 loop + ainvoke）。
"""

from __future__ import annotations

import logging
from asyncio import to_thread
from dataclasses import replace
from typing import cast

from app.adapters.llm.factory import get_model_gateway
from app.agents.classroom.checkpointer import (
    DEFAULT_LANGGRAPH_SCHEMA,
    build_async_postgres_checkpointer,
    build_memory_checkpointer,
    build_postgres_checkpointer,
    refuse_api_process,
)
from app.agents.classroom.graph import ClassroomTeachGraph
from app.agents.classroom.nodes import policy_node
from app.agents.classroom.types import TaskSemantics
from app.application.model_call import call_json_role
from app.contracts.model_outputs import ContractRef, TeachingReplyV1
from app.core.config import LOCAL_LIKE_ENVS, Settings, get_settings
from app.core.errors import AppError
from app.entrypoints.agent_worker.async_runtime import run_on_worker_loop
from app.modules.classroom.adapters.teach_graph_skeleton import SkeletonTeachGraphAdapter
from app.modules.classroom.ports.teach_graph import (
    TeachGraphPort,
    TeachGraphRequest,
    TeachGraphResult,
)
from app.modules.learning.public import get_learning_service

logger = logging.getLogger(__name__)


class WorkerTeachGraphAdapter(SkeletonTeachGraphAdapter):
    async def ainvoke(self, request: TeachGraphRequest) -> TeachGraphResult:
        fixed = dict(request.fixed_input)
        if "fake_candidate_parts" in fixed:
            return await super().ainvoke(request)
        if request.task_semantics not in {
            "explain_execution",
            "general_tutor",
            "explicit_help",
        }:
            raise ValueError("Classroom task semantics are unavailable")
        policy = policy_node(
            {
                "run_id": request.run_id,
                "task_semantics": cast(TaskSemantics, request.task_semantics),
                "dependency_resolution": list(fixed.get("dependency_resolution") or []),
                "authorized_source_refs": list(fixed.get("authorized_source_refs") or []),
            }
        )
        if policy["response_mode"] != "teach":
            return await super().ainvoke(request)

        owner_user_id = str(fixed.get("owner_user_id") or "")
        goal_id = str(fixed.get("goal_id") or "")
        curriculum_version = str(fixed.get("curriculum_version") or "")
        node = await to_thread(
            get_learning_service().current_classroom_node,
            owner_user_id=owner_user_id,
            goal_id=goal_id,
            curriculum_version=curriculum_version,
        )
        if not isinstance(node["node_id"], str) or not isinstance(
            node["lesson_script"], str
        ):
            raise ValueError("Classroom current node is invalid")
        raw_input = fixed.get("input")
        user_message = raw_input.get("text") if isinstance(raw_input, dict) else None
        if not isinstance(user_message, str) or not user_message.strip():
            user_message = "请继续讲解当前课稿。"
        decision = {
            "action": "ask_question",
            "script_level": "L0",
            "intensity": "explain",
            "dial": 0.0,
            "proposed_transition": None,
        }
        script = {
            "node_id": node["node_id"],
            "title": node["title"],
            "active_level": "L0",
            "levels": {"L0": node["lesson_script"]},
        }
        settings = get_settings()
        reply = await to_thread(
            call_json_role,
            role="teaching_reply",
            context={
                "trusted": {"current_node": node},
                "trusted_curriculum": {"script_excerpt": script},
                "committed_decision": decision,
                "untrusted_user": {"message": user_message},
            },
            parse=TeachingReplyV1.model_validate,
            contract_ref=ContractRef(id="TeachingReply", version="1"),
            timeout_ms=settings.model_timeout_ms_for_role("teaching_reply"),
            max_output_tokens=settings.model_max_output_tokens,
            gateway=get_model_gateway(),
            settings=settings,
            before_external_call=request.before_external_call,
        )
        if (
            reply.grounded_node_id != node["node_id"]
            or reply.committed_intensity != "explain"
            or reply.committed_dial != 0.0
            or reply.committed_proposed_transition is not None
        ):
            raise AppError(
                code="MODEL_OUTPUT_REJECTED",
                message="Teaching reply failed grounding validation",
                status_code=502,
            )
        fixed["model_candidate_parts"] = [
            {"kind": "text", "text": reply.assistant_message}
        ]
        result = await super().ainvoke(replace(request, fixed_input=fixed))
        committed = result.extras.get("committed_parts") or []
        if result.terminal_status == "succeeded" and any(
            part.get("kind") == "text" and part.get("text") == reply.assistant_message
            for part in committed
        ):
            return replace(
                result,
                message=reply.assistant_message,
                stream_visible_reply=True,
            )
        return result


async def resolve_worker_checkpointer_async(settings: Settings) -> object:
    """异步解析 checkpointer；有 DSN → AsyncPostgresSaver；prod 无 DSN → 拒启。"""
    refuse_api_process(service_name=settings.service_name)
    schema = (settings.langgraph_runtime_schema or DEFAULT_LANGGRAPH_SCHEMA).strip()
    dsn = (settings.langgraph_database_url or "").strip() or None
    if dsn:
        return await build_async_postgres_checkpointer(
            dsn,
            schema=schema,
            service_name=settings.service_name,
            run_setup=False,
        )
    if settings.app_env in LOCAL_LIKE_ENVS:
        logger.warning(
            "langgraph_checkpointer_memory_fallback app_env=%s reason=LANGGRAPH_DATABASE_URL_unset "
            "(IMP-14: MemorySaver local/test only; not production)",
            settings.app_env,
        )
        return build_memory_checkpointer()
    raise RuntimeError(
        "IMP-14: LANGGRAPH_DATABASE_URL required when APP_ENV is not local-like; "
        "refusing silent MemorySaver in staging/production"
    )


def resolve_worker_checkpointer(settings: Settings) -> object:
    """同步解析：无 DSN → Memory；有 DSN → 经粘滞 loop 装配 AsyncPostgresSaver。

    兼容测／旧调用方；生产有 DSN 时返回 AsyncSaver（须走 ainvoke）。
    """
    refuse_api_process(service_name=settings.service_name)
    dsn = (settings.langgraph_database_url or "").strip() or None
    if dsn:
        return run_on_worker_loop(resolve_worker_checkpointer_async(settings))
    if settings.app_env in LOCAL_LIKE_ENVS:
        logger.warning(
            "langgraph_checkpointer_memory_fallback app_env=%s reason=LANGGRAPH_DATABASE_URL_unset "
            "(IMP-14: MemorySaver local/test only; not production)",
            settings.app_env,
        )
        return build_memory_checkpointer()
    raise RuntimeError(
        "IMP-14: LANGGRAPH_DATABASE_URL required when APP_ENV is not local-like; "
        "refusing silent MemorySaver in staging/production"
    )


def resolve_worker_checkpointer_sync_compat(settings: Settings) -> object:
    """显式 sync ``PostgresSaver``（兼容／诊断）；**非**有 DSN 时的 worker 默认。"""
    refuse_api_process(service_name=settings.service_name)
    schema = (settings.langgraph_runtime_schema or DEFAULT_LANGGRAPH_SCHEMA).strip()
    dsn = (settings.langgraph_database_url or "").strip() or None
    if not dsn:
        raise ValueError("LANGGRAPH_DATABASE_URL required for sync compat checkpointer")
    return build_postgres_checkpointer(
        dsn,
        schema=schema,
        service_name=settings.service_name,
        run_setup=False,
    )


async def build_worker_teach_graph_async(
    settings: Settings | None = None,
) -> TeachGraphPort:
    """异步装配：有 DSN 时注入 AsyncPostgresSaver。"""
    cfg = settings or get_settings()
    refuse_api_process(service_name=cfg.service_name)
    checkpointer = await resolve_worker_checkpointer_async(cfg)
    agent = ClassroomTeachGraph(
        checkpointer=checkpointer,
        use_memory_checkpointer=False,
    )
    return WorkerTeachGraphAdapter(agent=agent)


def build_worker_teach_graph(settings: Settings | None = None) -> TeachGraphPort:
    """编译 ``ClassroomTeachGraph`` 并包成 Port；供 drain 注入。

    有 DSN 时经粘滞 loop 装配 Async 路径（IMP-14 默认）。
    """
    cfg = settings or get_settings()
    refuse_api_process(service_name=cfg.service_name)
    dsn = (cfg.langgraph_database_url or "").strip() or None
    if dsn:
        return run_on_worker_loop(build_worker_teach_graph_async(cfg))
    checkpointer = resolve_worker_checkpointer(cfg)
    agent = ClassroomTeachGraph(
        checkpointer=checkpointer,
        use_memory_checkpointer=False,
    )
    return WorkerTeachGraphAdapter(agent=agent)
