"""M5 · task_semantics 服务端解析钩子（契约冻结 §1）。

生产源：API／Command 受理写入；客户端不得自报枚举。
本波仅占位规则；完整依赖两维表留给后续／灵枢波次。
"""

from __future__ import annotations

from typing import Literal

from app.modules.classroom.contracts import ContextRef, RunIntent, TaskSemantics

ExplainHintRefTypes: frozenset[str] = frozenset(
    {
        "practice_snapshot",
        "practice_run",
        "execution_receipt",
    }
)


def resolve_task_semantics(
    *,
    intent: RunIntent,
    context_refs: list[ContextRef] | list[dict[str, str]],
) -> TaskSemantics | None:
    """从已鉴权 intent + context_refs 解析教学语义。

    - ``request_help`` → 恒为 ``explicit_help``
    - ``user_turn`` + 练习／执行类 ref → ``explain_execution``
    - ``user_turn`` 其它 → ``general_tutor``
    - cancel／retry／approval → ``None``（不写入新教学语义）
    """
    if intent == "request_help":
        return "explicit_help"
    if intent != "user_turn":
        return None

    for item in context_refs:
        ref_type = item.ref_type if isinstance(item, ContextRef) else str(item.get("ref_type", ""))
        if ref_type in ExplainHintRefTypes:
            return "explain_execution"
    return "general_tutor"


def is_teaching_intent(intent: RunIntent) -> bool:
    return intent in ("user_turn", "request_help")


OutcomeLiteral = Literal["completed", "limited", "failed", "cancelled"]
