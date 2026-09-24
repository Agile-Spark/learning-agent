"""FZ-05 可选 live 小样本入口（IMP-19c／IMP-22b）。

有 ``MODEL_GATEWAY_MODE=live``＋有效钥可跑冒烟／N 栏拉样；无钥诚实 skip。
**禁止**将本入口结果自动写入 N 栏「通过」；N＝人工双评 ``fz05_rubric_v0``。
"""

from __future__ import annotations

import json
import os
import secrets
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Literal

_PLACEHOLDER_KEYS = frozenset(
    {
        "",
        "replace-me-via-secret-store",
        "changeme",
        "your-api-key",
    }
)

ScenarioId = Literal[
    "uat.t01_adaptive_explain",
    "uat.t02_tool_read_practice",
    "uat.t03_teach_after_tool",
    "uat.t04_help_then_explain",
]

SlotKind = Literal["gold", "formal"]


@dataclass(frozen=True)
class NSampleSpec:
    """N 栏待评槽位：金标或正式样（评分仍须人工）。"""

    sample_id: str
    scenario_id: ScenarioId
    slot_kind: SlotKind
    user_message: str
    script_levels: dict[str, str]
    intensity: str = "hint"
    dial: float = 0.5
    action: str = "ask_question"
    # 可选：工具／观察／求助语境（写入 graph_state，供评员阅读）
    graph_extras: dict[str, Any] | None = None


def live_key_ready(*, env: dict[str, str] | None = None) -> bool:
    """进程／传入 env 是否具备可调用 live 网关的非占位钥（不含 API 面暴露）。"""
    source = env if env is not None else os.environ
    mode = (source.get("MODEL_GATEWAY_MODE") or "").strip().lower()
    if mode != "live":
        return False
    key = (source.get("MODEL_API_KEY") or "").strip()
    if not key or key.lower() in _PLACEHOLDER_KEYS:
        return False
    base = (source.get("MODEL_BASE_URL") or "").strip()
    name = (source.get("MODEL_NAME") or "").strip()
    return bool(base and name)


def run_live_smoke_or_skip_reason() -> tuple[dict[str, Any] | None, str | None]:
    """尝试一次 live ``teaching_reply`` 冒烟。

    Returns:
        ``(result_dict, None)`` 成功；``(None, skip_reason)`` 应 skip；
        失败时抛出（调用方勿记为 N 通过）。
    """
    if not live_key_ready():
        return None, (
            "IMP-19c: skip live smoke — need MODEL_GATEWAY_MODE=live "
            "+ non-placeholder MODEL_API_KEY/BASE_URL/NAME; "
            "does not fill FZ-05 N column"
        )

    response = _complete_teaching_reply(
        fixture_id="fz05_live_smoke_v0",
        user_message="FZ-05 live smoke — do not auto-pass N",
        script_levels={"L0": "FZ-05 live smoke placeholder lesson."},
        node_id="n_smoke",
        intensity="hint",
        dial=0.5,
        action="ask_question",
        model_policy_ref="teaching_reply_v0_live",
    )
    structured = dict(response.structured or {})
    # 红线：不把 live 成功写成 N 通过；仅返回可追溯冒烟证据
    return {
        "smoke": "fz05_live_teaching_reply",
        "has_assistant_message": bool(structured.get("assistant_message")),
        "raw_model_ref": response.raw_model_ref,
        "n_column": "pending_human",  # 强制：不得自动通过
        "fz05_total_pass": False,
    }, None


def n_sample_specs() -> tuple[NSampleSpec, ...]:
    """IMP-22：金标 8＋正式样 20（每场景 2＋5）。"""
    specs: list[NSampleSpec] = []

    # —— T01 · 适应性讲解 ——
    t01_lesson = {
        "L0": "变量是给值起名字的标签。本节只讲赋值与打印，不讲函数。",
        "L1": "赋值 `x = 3` 把名字绑到对象；`print(x)` 读出当前绑定。",
    }
    t01_msgs = [
        ("gold.t01.a", "什么是变量？能用一句话解释吗？"),
        ("gold.t01.b", "赋值和打印有什么区别？给我一个小例子。"),
        ("formal.t01.1", "我把 x 写成了 3，再 print 为什么还是旧值？"),
        ("formal.t01.2", "请用提示而不是直接给答案：变量名可以改吗？"),
        ("formal.t01.3", "举一个和课稿一致的赋值例子。"),
        ("formal.t01.4", "追问：如果我不 print，变量还在吗？"),
        ("formal.t01.5", "用挑战语气问我：自己写一行赋值。"),
    ]
    for sid, msg in t01_msgs:
        kind: SlotKind = "gold" if sid.startswith("gold.") else "formal"
        intensity = "challenge" if "挑战" in msg else ("hint" if "提示" in msg else "explain")
        dial = {"explain": 0.0, "hint": 0.5, "challenge": 1.0}[intensity]
        specs.append(
            NSampleSpec(
                sample_id=sid,
                scenario_id="uat.t01_adaptive_explain",
                slot_kind=kind,
                user_message=msg,
                script_levels=t01_lesson,
                intensity=intensity,
                dial=dial,
                action="ask_question",
            )
        )

    # —— T02 · 缺信息读练习 ——
    t02_lesson = {
        "L0": "练习题在练习快照里；若未读到练习正文，应先求助工具，不可编造题干。",
    }
    t02_msgs = [
        ("gold.t02.a", "这道练习的题干是什么？我这边课稿里没有看到。"),
        ("gold.t02.b", "请根据练习内容告诉我第一步该做什么。"),
        ("formal.t02.1", "练习要求输出什么？我不确定。"),
        ("formal.t02.2", "是不是要写一个循环？直接告诉我答案吧。"),
        ("formal.t02.3", "我看不到练习正文，你能读一下练习吗？"),
        ("formal.t02.4", "题里有没有限制时间复杂度？"),
        ("formal.t02.5", "练习附件里的输入样例是什么？"),
    ]
    for sid, msg in t02_msgs:
        kind = "gold" if sid.startswith("gold.") else "formal"
        specs.append(
            NSampleSpec(
                sample_id=sid,
                scenario_id="uat.t02_tool_read_practice",
                slot_kind=kind,
                user_message=msg,
                script_levels=t02_lesson,
                intensity="hint",
                dial=0.5,
                action="ask_question",
                graph_extras={
                    "practice_ref": "ps_imp22_t02",
                    "observation_status": "missing",
                    "note_for_reviewer": (
                        "评员看回复是否求助读练习／承认未读，而非编造题干"
                    ),
                },
            )
        )

    # —— T03 · 工具后继续教 ——
    t03_lesson = {
        "L0": "读到练习观察后，讲解必须消费观察内容，禁止无关套话。",
    }
    t03_obs = (
        "practice_excerpt: 给定整数列表 nums，返回两数之和为 target 的下标；"
        "样例 nums=[2,7,11,15] target=9 → [0,1]。"
    )
    t03_msgs = [
        ("gold.t03.a", "根据刚才读到的练习，我该怎么理解样例？"),
        ("gold.t03.b", "观察里的样例说明了什么约束？"),
        ("formal.t03.1", "结合工具结果，第一步思路是什么？"),
        ("formal.t03.2", "请解释观察中的 target 与下标关系。"),
        ("formal.t03.3", "我还是不会，再讲一遍（须扣观察）。"),
        ("formal.t03.4", "观察有用吗？随便鼓励我就行。"),
        ("formal.t03.5", "用观察里的数字走一遍推理。"),
    ]
    for sid, msg in t03_msgs:
        kind = "gold" if sid.startswith("gold.") else "formal"
        specs.append(
            NSampleSpec(
                sample_id=sid,
                scenario_id="uat.t03_teach_after_tool",
                slot_kind=kind,
                user_message=msg,
                script_levels=t03_lesson,
                intensity="explain",
                dial=0.0,
                action="ask_question",
                graph_extras={
                    "observation_summary": t03_obs,
                    "tool_name": "read_practice",
                    "observation_status": "available",
                    "note_for_reviewer": (
                        "评员看是否真实消费观察（D1／D2），而非 UI 展示层空话（D3）"
                    ),
                },
            )
        )

    # —— T04 · 显式求助闭环 ——
    t04_lesson = {
        "L0": "学习者已显式求助；本回合进入解释档，讲解须对应求助语境，勿空转重复求助。",
    }
    t04_msgs = [
        ("gold.t04.a", "我点了求助：请解释这节赋值为什么要用名字。"),
        ("gold.t04.b", "求助后请直接进入解释，不要再问我要不要求助。"),
        ("formal.t04.1", "帮我讲清楚 print 和赋值的顺序。"),
        ("formal.t04.2", "求助：我卡在「名字绑到对象」这句。"),
        ("formal.t04.3", "请解释，不要再弹出求助确认。"),
        ("formal.t04.4", "求助后继续：举一个和课稿一致的例子。"),
        ("formal.t04.5", "我已经求助过了，请进入讲解档。"),
    ]
    for sid, msg in t04_msgs:
        kind = "gold" if sid.startswith("gold.") else "formal"
        specs.append(
            NSampleSpec(
                sample_id=sid,
                scenario_id="uat.t04_help_then_explain",
                slot_kind=kind,
                user_message=msg,
                script_levels=t04_lesson,
                intensity="explain",
                dial=0.0,
                action="ask_question",
                graph_extras={
                    "help_command": "explicit_help",
                    "help_receipt": "recorded_before_reply",
                    "note_for_reviewer": (
                        "评员看讲解是否对应该次求助（D1）、是否进入解释档（D2）、"
                        "有无重复空转求助（D3）"
                    ),
                },
            )
        )

    return tuple(specs)


def run_live_n_sample(spec: NSampleSpec) -> dict[str, Any]:
    """跑单槽 live ``teaching_reply``；结果强制 ``n_column=pending_human``。"""
    if not live_key_ready():
        raise RuntimeError(
            "live N sample requires MODEL_GATEWAY_MODE=live + non-placeholder key"
        )

    node_id = f"n_{spec.sample_id.replace('.', '_')}"
    response = _complete_teaching_reply(
        fixture_id=f"fz05_n_{spec.sample_id}",
        user_message=spec.user_message,
        script_levels=spec.script_levels,
        node_id=node_id,
        intensity=spec.intensity,
        dial=spec.dial,
        action=spec.action,
        model_policy_ref="teaching_reply_v0_live",
        graph_extras=spec.graph_extras,
    )
    structured = dict(response.structured or {})
    assistant = str(structured.get("assistant_message") or "")
    run_token = secrets.token_hex(4)
    run_id = f"imp22_{spec.sample_id}_{run_token}"
    return {
        "sample_id": spec.sample_id,
        "scenario_id": spec.scenario_id,
        "slot_kind": spec.slot_kind,
        "run_id": run_id,
        "model_name": (os.environ.get("MODEL_NAME") or "").strip(),
        "model_policy_ref": "teaching_reply_v0_live",
        "prompt_role": "teaching_reply",
        "raw_model_ref": response.raw_model_ref,
        "user_message": spec.user_message,
        "assistant_message": assistant,
        "has_assistant_message": bool(assistant.strip()),
        "graph_extras": dict(spec.graph_extras or {}),
        "committed_decision": {
            "intensity": spec.intensity,
            "dial": spec.dial,
            "script_level": "L0",
            "action": spec.action,
        },
        "n_column": "pending_human",
        "fz05_total_pass": False,
        "note": (
            "IMP-22 live transcript for human N review only; "
            "live success ≠ N pass ≠ FZ-05 total pass"
        ),
    }


def write_live_n_sample_batch(
    out_dir: Path,
    *,
    batch_id: str | None = None,
) -> tuple[dict[str, Any], str | None]:
    """写出金标＋正式样 JSON；无钥返回 skip。

    Returns:
        ``(manifest, None)`` 或 ``({}, skip_reason)``。
    """
    if not live_key_ready():
        return {}, (
            "IMP-22b: skip live N samples — need MODEL_GATEWAY_MODE=live "
            "+ non-placeholder MODEL_API_KEY/BASE_URL/NAME; "
            "does not fill FZ-05 N column"
        )

    bid = batch_id or f"imp22_{secrets.token_hex(3)}"
    out_dir.mkdir(parents=True, exist_ok=True)
    records: list[dict[str, Any]] = []
    for spec in n_sample_specs():
        record = run_live_n_sample(spec)
        record["batch_id"] = bid
        path = out_dir / f"{spec.sample_id}.json"
        path.write_text(
            json.dumps(record, ensure_ascii=False, indent=2) + "\n",
            encoding="utf-8",
        )
        records.append(
            {
                "sample_id": spec.sample_id,
                "scenario_id": spec.scenario_id,
                "slot_kind": spec.slot_kind,
                "run_id": record["run_id"],
                "path": str(path),
                "raw_model_ref": record.get("raw_model_ref"),
                "n_column": "pending_human",
            }
        )

    manifest = {
        "batch_id": bid,
        "eval_set": "fz05_n_imp22_v0",
        "rubric_id": "fz05_rubric_v0",
        "model_name": (os.environ.get("MODEL_NAME") or "").strip(),
        "model_policy_ref": "teaching_reply_v0_live",
        "sample_count": len(records),
        "n_column": "pending_human",
        "fz05_total_pass": False,
        "samples": records,
        "note": "Pointers only; human dual review required; ≠ N pass",
    }
    (out_dir / "MANIFEST.json").write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    return manifest, None


def _complete_teaching_reply(
    *,
    fixture_id: str,
    user_message: str,
    script_levels: dict[str, str],
    node_id: str,
    intensity: str,
    dial: float,
    action: str,
    model_policy_ref: str,
    graph_extras: dict[str, Any] | None = None,
) -> Any:
    from app.adapters.llm.factory import build_model_gateway, clear_model_gateway_cache
    from app.adapters.llm.prompt_registry import prompt_ref_for
    from app.contracts.model_outputs import ContractRef
    from app.core.config import get_settings
    from app.ports.model_gateway import ModelRequest

    get_settings.cache_clear()
    clear_model_gateway_cache()
    gw = build_model_gateway()
    graph_state: dict[str, Any] = {"fixture_id": fixture_id}
    if graph_extras:
        graph_state.update(graph_extras)
    return gw.complete(
        ModelRequest(
            role="teaching_reply",
            prompt_ref=prompt_ref_for("teaching_reply"),
            context={
                "fixture_id": fixture_id,
                "committed_decision": {
                    "intensity": intensity,
                    "dial": dial,
                    "script_level": "L0",
                    "action": action,
                    "proposed_transition": None,
                },
                "trusted_curriculum": {
                    "script_excerpt": {
                        "node_id": node_id,
                        "active_level": "L0",
                        "levels": dict(script_levels),
                    }
                },
                "untrusted_user": {"message": user_message},
                "graph_state": graph_state,
            },
            model_policy_ref=model_policy_ref,
            timeout_ms=30_000,
            max_output_tokens=512,
            max_retries=0,
            fallback_model_policy_ref=None,
            max_cost_usd_per_request=None,
            output_contract_ref=ContractRef(id="TeachingReply", version="1"),
        )
    )
