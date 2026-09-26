"""教学图确定性节点（控制面；Reply／Plan 可用 Fake 注入代替模型）。"""

from __future__ import annotations

from typing import Any

from app.agents.classroom.guard import guard_candidate_parts
from app.agents.classroom.state import TeachingGraphState
from app.agents.classroom.types import (
    CandidatePart,
    DependencyItem,
    PlanProposal,
    ResponseMode,
    TaskSemantics,
)


def _trace(state: TeachingGraphState, step: str) -> list[str]:
    return [*(state.get("route_trace") or []), step]


def _deps(state: TeachingGraphState) -> list[DependencyItem]:
    return list(state.get("dependency_resolution") or [])


def policy_node(state: TeachingGraphState) -> dict[str, Any]:
    """只读 ``task_semantics`` + 依赖终裁 → ``response_mode``／缺失 task refs。

    禁止用 Prompt 暗示区分语义；本节点是程序路由权威。
    """
    semantics: TaskSemantics = state["task_semantics"]
    deps = _deps(state)

    authority_ok = True
    task_required_ok = True
    missing_task_refs: list[str] = []

    for item in deps:
        req = item.get("requirement")
        avail = item.get("availability", "ok")
        ref = item.get("ref", "")
        if req == "authority" and avail == "unavailable":
            authority_ok = False
        if req == "task_required" and avail == "unavailable":
            task_required_ok = False
            if ref:
                missing_task_refs.append(ref)

    response_mode: ResponseMode
    if not authority_ok:
        response_mode = "safe"
    elif (
        semantics in ("explain_execution", "explicit_help")
        and not task_required_ok
    ):
        # L3-R：explicit_help 本回合仍绑该次执行时同 explain_execution（冻结 §3.2）
        response_mode = "limited"
    else:
        response_mode = "teach"

    return {
        "authority_ok": authority_ok,
        "task_required_ok": task_required_ok,
        "missing_task_refs": missing_task_refs,
        "response_mode": response_mode,
        "route_trace": _trace(state, f"policy:{semantics}:{response_mode}"),
    }


def help_node(state: TeachingGraphState) -> dict[str, Any]:
    """显式求助：先记 Help 收据占位（完整 Command 留给玄武接线）。"""
    if state["task_semantics"] != "explicit_help":
        return {
            "help_receipt": None,
            "route_trace": _trace(state, "help:skip"),
        }
    receipt = {
        "command": "request_help",
        "status": "recorded",
        "run_id": state["run_id"],
    }
    return {
        "help_receipt": receipt,
        "route_trace": _trace(state, "help:recorded"),
    }


def plan_node(state: TeachingGraphState) -> dict[str, Any]:
    """生成受限提议；Fake 可注入 ``fake_plan``。"""
    mode: ResponseMode = state.get("response_mode") or "teach"
    fake = state.get("fake_plan")
    if fake is not None:
        plan: PlanProposal = {**fake, "response_mode": fake.get("response_mode", mode)}
        return {"plan": plan, "route_trace": _trace(state, "plan:fake")}

    if mode == "safe":
        plan = {"response_mode": "safe", "next_action": "safe", "source_refs": []}
    elif mode == "limited":
        plan = {"response_mode": "limited", "next_action": "reply", "source_refs": []}
    else:
        auth_refs = list(state.get("authorized_source_refs") or [])
        plan = {
            "response_mode": "teach",
            "next_action": "reply",
            "source_refs": auth_refs[:1],
        }
    return {"plan": plan, "route_trace": _trace(state, f"plan:{plan['next_action']}")}


def gate_node(state: TeachingGraphState) -> dict[str, Any]:
    """校验提议与工具能力；禁止动作不得产生执行收据。"""
    plan = state.get("plan") or {}
    next_action = plan.get("next_action", "reply")
    tool_name = plan.get("tool_name")
    allowed = frozenset(state.get("allowed_tools") or [])
    receipts = list(state.get("action_receipts") or [])

    if next_action == "tool_read" and tool_name:
        if tool_name not in allowed:
            receipts.append(
                {
                    "tool_name": tool_name,
                    "status": "rejected",
                    "reason": "forbidden_or_unregistered_tool",
                }
            )
            return {
                "gate_decision": "forbidden",
                "action_receipts": receipts,
                "route_trace": _trace(state, f"gate:reject:{tool_name}"),
            }
        # 授权工具：转 observe；executed／observed 由 observe_node 按 Fake 副作用诚实登记
        return {
            "gate_decision": "observe",
            "action_receipts": receipts,
            "route_trace": _trace(state, f"gate:observe:{tool_name}"),
        }

    if next_action == "forbidden":
        return {
            "gate_decision": "forbidden",
            "action_receipts": receipts,
            "route_trace": _trace(state, "gate:forbidden"),
        }

    if next_action == "safe" or state.get("response_mode") == "safe":
        return {
            "gate_decision": "safe",
            "action_receipts": receipts,
            "route_trace": _trace(state, "gate:safe"),
        }

    return {
        "gate_decision": "reply",
        "action_receipts": receipts,
        "route_trace": _trace(state, "gate:reply"),
    }


def observe_node(state: TeachingGraphState) -> dict[str, Any]:
    """工具观察／Fake 执行节点。

    - 有 ``fake_tool_side_effect``（或 observation.side_effect）→ ``status=executed``
      ＋可测 Fake 副作用记录（IMP-20a；**禁止**把 observed 改名冒充）。
    - 否则诚实登记 ``status=observed`` 占位（无副作用）。
    生产真沙箱／工具链边界见 FZ-05 ``T02.production_tool_boundary``。
    """
    plan = state.get("plan") or {}
    tool_name = plan.get("tool_name")
    fake = state.get("fake_observation")
    side_effect = state.get("fake_tool_side_effect")
    if side_effect is None and isinstance(fake, dict):
        nested = fake.get("side_effect")
        if isinstance(nested, dict):
            side_effect = nested

    if fake is not None:
        obs = {**fake, "tool_name": fake.get("tool_name", tool_name)}
    else:
        obs = {
            "tool_name": tool_name,
            "summary": "observe_placeholder",
            "ok": True,
        }
    observations = [*(state.get("observations") or []), obs]
    receipts = list(state.get("action_receipts") or [])
    fake_effects = list(state.get("fake_side_effects") or [])

    if tool_name and side_effect is not None:
        receipt_id = f"fake_exec:{state.get('run_id', 'run')}:{tool_name}:{len(receipts)}"
        effect_record = {
            "receipt_id": receipt_id,
            "tool_name": str(tool_name),
            "side_effect": dict(side_effect),
        }
        fake_effects.append(effect_record)
        receipts.append(
            {
                "tool_name": str(tool_name),
                "status": "executed",
                "reason": "fake_authorized_tool_side_effect",
                "receipt_id": receipt_id,
                "side_effect": dict(side_effect),
            }
        )
        return {
            "observations": observations,
            "action_receipts": receipts,
            "fake_side_effects": fake_effects,
            "route_trace": _trace(state, f"observe:executed:{tool_name}"),
        }

    if tool_name:
        receipts.append(
            {
                "tool_name": str(tool_name),
                "status": "observed",
                "reason": "observe_placeholder_no_side_effect",
            }
        )
    return {
        "observations": observations,
        "action_receipts": receipts,
        "fake_side_effects": fake_effects,
        "route_trace": _trace(state, f"observe:placeholder:{tool_name or 'none'}"),
    }


def reply_node(state: TeachingGraphState) -> dict[str, Any]:
    """生成可见候选；优先 Fake 注入，否则按 response_mode 确定性模板。

    IMP-15b／DRILL-F9：``explicit_help`` 时 Help 业务事实已由 accept（``request_help``）
    落库；本节点为回复路径注入点。诚实：独立 Help Command 表尚未接线，
    ``help_node`` 收据仅为图内占位——注入在 Help 提交事务**之外**。
    """
    if state.get("task_semantics") == "explicit_help":
        from app.core.drill_fault import raise_if_help_reply_fault

        raise_if_help_reply_fault(run_id=str(state.get("run_id") or "") or None)

    mode: ResponseMode = state.get("response_mode") or "teach"
    fake = state.get("fake_candidate_parts")
    if fake is not None:
        return {
            "candidate_parts": list(fake),
            "route_trace": _trace(state, "reply:fake"),
        }

    model_parts = state.get("model_candidate_parts")
    if model_parts is not None:
        return {
            "candidate_parts": list(model_parts),
            "route_trace": _trace(state, "reply:model"),
        }

    parts: list[CandidatePart]
    if mode == "safe":
        parts = [{"kind": "safe_notice", "text": "authority_unavailable"}]
    elif mode == "limited":
        parts = [
            {
                "kind": "limited_help",
                "text": "general_curriculum_help_template",
            }
        ]
    else:
        refs = list(state.get("authorized_source_refs") or [])
        parts = [{"kind": "text", "text": "teach_ok"}]
        if refs:
            parts.append({"kind": "citation", "source_ref": refs[0], "text": "cite"})
    return {
        "candidate_parts": parts,
        "route_trace": _trace(state, f"reply:{mode}"),
    }


def guard_node(state: TeachingGraphState) -> dict[str, Any]:
    mode: ResponseMode = state.get("response_mode") or "teach"
    verdict = guard_candidate_parts(
        candidates=list(state.get("candidate_parts") or []),
        authorized_source_refs=frozenset(state.get("authorized_source_refs") or []),
        missing_task_refs=frozenset(state.get("missing_task_refs") or []),
        response_mode=mode,
        action_receipts=list(state.get("action_receipts") or []),
    )
    return {
        "candidate_parts": verdict.accepted,
        "guard_rejected": verdict.rejected,
        "guard_reasons": verdict.reasons,
        "route_trace": _trace(
            state,
            f"guard:acc={len(verdict.accepted)}:rej={len(verdict.rejected)}",
        ),
    }


def commit_node(state: TeachingGraphState) -> dict[str, Any]:
    """提交可发布 Parts + Run 终态（内存结果；journal 接线留给玄武）。"""
    mode: ResponseMode = state.get("response_mode") or "teach"
    authority_ok = bool(state.get("authority_ok", True))
    parts = list(state.get("candidate_parts") or [])

    if not authority_ok or mode == "safe":
        # T05-A：无成功教学提交
        teaching = [p for p in parts if p.get("kind") not in ("safe_notice",)]
        committed = [p for p in parts if p.get("kind") == "safe_notice"]
        return {
            "committed_parts": committed,
            "status": "failed",
            "outcome": "failed",
            "original_task_completed": False,
            "route_trace": _trace(
                state,
                f"commit:failed:dropped_teaching={len(teaching)}",
            ),
        }

    if mode == "limited":
        return {
            "committed_parts": parts,
            "status": "succeeded",
            "outcome": "limited",
            "original_task_completed": False,
            "route_trace": _trace(state, "commit:limited"),
        }

    return {
        "committed_parts": parts,
        "status": "succeeded",
        "outcome": "completed",
        "original_task_completed": True,
        "route_trace": _trace(state, "commit:completed"),
    }


def route_after_gate(state: TeachingGraphState) -> str:
    decision = state.get("gate_decision") or "reply"
    if decision == "observe":
        return "observe"
    if decision in ("safe", "forbidden"):
        return "reply"
    return "reply"


def route_after_observe(_state: TeachingGraphState) -> str:
    return "reply"
