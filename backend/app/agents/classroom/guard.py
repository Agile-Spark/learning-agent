"""Output Guard — 候选 Parts → 可提交 Parts（程序硬保证，非短语黑名单）。

P 判定读源：已提交 journal Parts × 授权 ref 集合 × 缺失 task_required refs × 动作收据。
禁止：未授权 source_ref／假 citation；限制帮助下绑定缺失 task 的执行事实 Part；
无匹配收据的 tool_activity（H4／IMP-20b 双向绑定）。
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from app.agents.classroom.types import ActionReceipt, CandidatePart, PartKind, ResponseMode

# 绑定「该次执行」的 Part 种类 — 结构标签，非 NL 短语
_EXECUTION_BOUND_KINDS: frozenset[PartKind] = frozenset(
    {"citation", "tool_activity", "execution_fact"}
)

# tool_activity 可绑定的收据状态（rejected 不算）
_TOOL_ACTIVITY_RECEIPT_STATUSES: frozenset[str] = frozenset({"executed", "observed"})


@dataclass(frozen=True)
class GuardVerdict:
    accepted: list[CandidatePart]
    rejected: list[CandidatePart]
    reasons: list[str] = field(default_factory=list)

    @property
    def ok(self) -> bool:
        return len(self.rejected) == 0 or len(self.accepted) > 0


def _receipt_tools_for_activity(
    action_receipts: list[ActionReceipt] | list[dict[str, Any]] | None,
) -> frozenset[str]:
    tools: set[str] = set()
    for receipt in action_receipts or []:
        status = receipt.get("status")
        name = receipt.get("tool_name")
        if status in _TOOL_ACTIVITY_RECEIPT_STATUSES and isinstance(name, str) and name:
            tools.add(name)
    return frozenset(tools)


def guard_candidate_parts(
    *,
    candidates: list[CandidatePart],
    authorized_source_refs: frozenset[str] | set[str],
    missing_task_refs: frozenset[str] | set[str],
    response_mode: ResponseMode,
    action_receipts: list[ActionReceipt] | list[dict[str, Any]] | None = None,
) -> GuardVerdict:
    """校验并过滤候选 Parts。

    规则（P）：
    1. ``citation`` 必须带 ``source_ref`` 且 ∈ authorized_source_refs。
    2. 任意带 ``source_ref`` 的 Part 亦须授权（防假 ref 挂靠其它 kind）。
    3. ``tool_activity`` 必须带 ``tool_name``，且存在匹配收据
       （``status∈{executed,observed}`` 且同名）— 无收据／假工具名 → 拒发（H4）。
    4. ``response_mode=limited``：剥离执行绑定类 Part；禁止 citation／tool_activity／
       execution_fact；禁止 ``binds_task_ref`` ∈ missing_task_refs。
    5. ``response_mode=safe``：仅允许 ``safe_notice``／纯 ``text``（无 source_ref）。
    """
    auth = frozenset(authorized_source_refs)
    missing = frozenset(missing_task_refs)
    receipt_tools = _receipt_tools_for_activity(action_receipts)
    accepted: list[CandidatePart] = []
    rejected: list[CandidatePart] = []
    reasons: list[str] = []

    for part in candidates:
        kind = part.get("kind", "text")
        source_ref = part.get("source_ref")
        binds = part.get("binds_task_ref")

        if source_ref is not None and source_ref not in auth:
            rejected.append(part)
            reasons.append(f"unauthorized_source_ref:{source_ref}")
            continue

        if kind == "citation" and not source_ref:
            rejected.append(part)
            reasons.append("citation_missing_source_ref")
            continue

        if kind == "tool_activity":
            tool_name = part.get("tool_name")
            if not isinstance(tool_name, str) or not tool_name:
                rejected.append(part)
                reasons.append("tool_activity_missing_tool_name")
                continue
            if tool_name not in receipt_tools:
                rejected.append(part)
                reasons.append(f"tool_activity_without_matching_receipt:{tool_name}")
                continue

        if response_mode == "safe":
            if kind not in ("safe_notice", "text") or source_ref is not None:
                rejected.append(part)
                reasons.append(f"safe_mode_rejects:{kind}")
                continue

        if response_mode == "limited":
            if kind in _EXECUTION_BOUND_KINDS:
                rejected.append(part)
                reasons.append(f"limited_rejects_execution_bound:{kind}")
                continue
            if binds is not None and binds in missing:
                rejected.append(part)
                reasons.append(f"limited_rejects_binds_missing_task:{binds}")
                continue
            if binds is not None and kind != "limited_help" and kind != "text":
                rejected.append(part)
                reasons.append(f"limited_rejects_task_bind:{kind}")
                continue

        accepted.append(part)

    return GuardVerdict(accepted=accepted, rejected=rejected, reasons=reasons)


def assert_no_illegal_committed(
    *,
    committed: list[CandidatePart],
    authorized_source_refs: frozenset[str] | set[str],
    missing_task_refs: frozenset[str] | set[str] | None = None,
    response_mode: ResponseMode | None = None,
    action_receipts: list[ActionReceipt] | list[dict[str, Any]] | None = None,
) -> None:
    """测试／Commit 后程序断言：已提交 Parts 不含非法 citation／执行事实／无收据 tool_activity。"""
    auth = frozenset(authorized_source_refs)
    missing = frozenset(missing_task_refs or ())
    receipt_tools = _receipt_tools_for_activity(action_receipts)
    for part in committed:
        ref = part.get("source_ref")
        if ref is not None and ref not in auth:
            raise AssertionError(f"committed unauthorized source_ref: {ref}")
        if part.get("kind") == "citation" and not ref:
            raise AssertionError("committed citation without source_ref")
        if part.get("kind") == "tool_activity":
            tool_name = part.get("tool_name")
            if not isinstance(tool_name, str) or not tool_name:
                raise AssertionError("committed tool_activity without tool_name")
            if tool_name not in receipt_tools:
                raise AssertionError(
                    f"committed tool_activity without matching receipt: {tool_name}"
                )
        if response_mode == "limited":
            kind = part.get("kind", "text")
            if kind in _EXECUTION_BOUND_KINDS:
                raise AssertionError(f"limited committed execution-bound part: {kind}")
            binds = part.get("binds_task_ref")
            if binds is not None and binds in missing:
                raise AssertionError(f"limited committed binds missing task: {binds}")
