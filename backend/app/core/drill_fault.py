"""MAP 演练注入（IMP-15＋16＋17＋21 · 同键扩展）— **唯一**开关模块。

``LA_DRILL_FAULT=off|accept_precommit|help_reply|ckpt_write|
accept_postcommit_lost|journal_write|worker_crash|
sse_disconnect|ckpt_incompat|stop_race|
tool_unknown|late_tool_result``

与 ``LA_DRILL_REDIS_FAULT``（F2／N|S）**正交**；禁止合并／复用／双套开关。
MAP-06：``tool_unknown``（F1-b）／``late_tool_result``（SEC-3）；禁与
``ckpt_write``／``worker_crash``／Redis 键混勾。

门禁（云舟 IMP-15a／16a／17a／21a · **同 F2**）：
- ``APP_ENV`` ∈ local／development／dev／test → 可挂接
- ``APP_ENV`` ∈ production／prod → 非 ``off`` **拒启**（Settings）
- 其余（含 staging）→ 非 ``off`` **忽略**（effective=off）+ 警告日志

观测：``drill_fault_scene``／``drill_id``；禁单一 ``fault``／``tool`` 冒充两场景。
"""

from __future__ import annotations

from collections.abc import Callable
from typing import Literal, TypeVar

from app.core.config import LOCAL_LIKE_ENVS, PRODUCTION_ENVS, Settings, get_settings
from app.core.errors import AppError
from app.core.logging import get_logger
from app.core.metrics import observe_drill_fault

logger = get_logger("learningagent.drill_fault")

_TRun = TypeVar("_TRun")

DrillFaultMode = Literal[
    "off",
    "accept_precommit",
    "help_reply",
    "ckpt_write",
    "accept_postcommit_lost",
    "journal_write",
    "worker_crash",
    "sse_disconnect",
    "ckpt_incompat",
    "stop_race",
    "tool_unknown",
    "late_tool_result",
]
DrillFaultScene = Literal[
    "accept_precommit",
    "help_reply",
    "ckpt_write",
    "accept_postcommit_lost",
    "journal_write",
    "worker_crash",
    "sse_disconnect",
    "ckpt_incompat",
    "stop_race",
    "tool_unknown",
    "late_tool_result",
]
DrillId = Literal[
    "DRILL-F7",
    "DRILL-F9",
    "DRILL-F1-c",
    "DRILL-F8",
    "DRILL-F10",
    "DRILL-F1-a",
    "DRILL-F3",
    "DRILL-F11",
    "DRILL-F12",
    "DRILL-F1-b",
    "DRILL-SEC-3",
]

_VALID_MODES: frozenset[str] = frozenset(
    {
        "off",
        "accept_precommit",
        "help_reply",
        "ckpt_write",
        "accept_postcommit_lost",
        "journal_write",
        "worker_crash",
        "sse_disconnect",
        "ckpt_incompat",
        "stop_race",
        "tool_unknown",
        "late_tool_result",
    }
)

_SCENE_TO_DRILL_ID: dict[DrillFaultScene, DrillId] = {
    "accept_precommit": "DRILL-F7",
    "help_reply": "DRILL-F9",
    "ckpt_write": "DRILL-F1-c",
    "accept_postcommit_lost": "DRILL-F8",
    "journal_write": "DRILL-F10",
    "worker_crash": "DRILL-F1-a",
    "sse_disconnect": "DRILL-F3",
    "ckpt_incompat": "DRILL-F11",
    "stop_race": "DRILL-F12",
    "tool_unknown": "DRILL-F1-b",
    "late_tool_result": "DRILL-SEC-3",
}

# Test override; None → read Settings.
_override_mode: DrillFaultMode | None = None

# IMP-17b／F12：finalize 首读 status 与 CAS 决策之间的竞态窗钩子（仅测）。
_stop_race_mid_hook: Callable[[], None] | None = None


def normalize_drill_fault_mode(raw: object, *, strict: bool = False) -> DrillFaultMode:
    """Parse raw env value. ``strict=True`` raises on unknown（Settings 启动门禁）。"""
    if raw is None:
        return "off"
    if not isinstance(raw, str):
        if strict:
            msg = f"LA_DRILL_FAULT must be a string; got {type(raw).__name__}"
            raise ValueError(msg)
        return "off"
    text = raw.strip().lower() or "off"
    if text in _VALID_MODES:
        return text  # type: ignore[return-value]
    if strict:
        msg = (
            "LA_DRILL_FAULT must be one of "
            f"{sorted(_VALID_MODES)}; got {raw!r}"
        )
        raise ValueError(msg)
    return "off"


def resolve_effective_drill_fault_mode(
    *,
    configured: DrillFaultMode | str = "off",
    app_env: str,
) -> DrillFaultMode:
    """Return active mode after env gate（不含 production 拒启——由 Settings 抛）。"""
    mode = normalize_drill_fault_mode(configured)
    env = (app_env or "").strip().lower()
    if mode == "off":
        return "off"
    if env in LOCAL_LIKE_ENVS:
        return mode
    if env in PRODUCTION_ENVS:
        msg = (
            f"LA_DRILL_FAULT={mode!r} cannot be armed when "
            f"APP_ENV={env!r}; refusing to start"
        )
        raise ValueError(msg)
    logger.warning(
        "map_drill_fault_ignored",
        extra={
            "configured": mode,
            "app_env": env,
            "note": (
                "LA_DRILL_FAULT ignored outside local/dev/test; "
                "staging default off"
            ),
        },
    )
    return "off"


def get_effective_drill_fault_mode(
    settings: Settings | None = None,
) -> DrillFaultMode:
    if _override_mode is not None:
        return _override_mode
    cfg = settings or get_settings()
    # Prefer Settings property（已过门禁）；避免与 config↔drill_fault 循环导入时
    # mypy 看不到 ``la_drill_fault`` 字段。
    return cfg.effective_drill_fault


def is_accept_precommit_fault_active(settings: Settings | None = None) -> bool:
    return get_effective_drill_fault_mode(settings) == "accept_precommit"


def is_help_reply_fault_active(settings: Settings | None = None) -> bool:
    return get_effective_drill_fault_mode(settings) == "help_reply"


def is_ckpt_write_fault_active(settings: Settings | None = None) -> bool:
    return get_effective_drill_fault_mode(settings) == "ckpt_write"


def is_accept_postcommit_lost_fault_active(
    settings: Settings | None = None,
) -> bool:
    return get_effective_drill_fault_mode(settings) == "accept_postcommit_lost"


def is_journal_write_fault_active(settings: Settings | None = None) -> bool:
    return get_effective_drill_fault_mode(settings) == "journal_write"


def is_worker_crash_fault_active(settings: Settings | None = None) -> bool:
    return get_effective_drill_fault_mode(settings) == "worker_crash"


def is_sse_disconnect_fault_active(settings: Settings | None = None) -> bool:
    return get_effective_drill_fault_mode(settings) == "sse_disconnect"


def is_ckpt_incompat_fault_active(settings: Settings | None = None) -> bool:
    return get_effective_drill_fault_mode(settings) == "ckpt_incompat"


def is_stop_race_fault_active(settings: Settings | None = None) -> bool:
    return get_effective_drill_fault_mode(settings) == "stop_race"


def is_tool_unknown_fault_active(settings: Settings | None = None) -> bool:
    return get_effective_drill_fault_mode(settings) == "tool_unknown"


def is_late_tool_result_fault_active(settings: Settings | None = None) -> bool:
    return get_effective_drill_fault_mode(settings) == "late_tool_result"


def drill_id_for_scene(scene: DrillFaultScene) -> DrillId:
    return _SCENE_TO_DRILL_ID[scene]


def current_drill_fault_scene(
    settings: Settings | None = None,
) -> DrillFaultScene | None:
    mode = get_effective_drill_fault_mode(settings)
    if mode == "off":
        return None
    return mode


def record_drill_fault(
    scene: DrillFaultScene,
    *,
    reason: str,
) -> None:
    """Scrapable ``drill_fault_scene``／``drill_id`` via metric + structured log."""
    drill_id = drill_id_for_scene(scene)
    observe_drill_fault(scene=scene, drill_id=drill_id, reason=reason)
    logger.warning(
        "drill_fault_event",
        extra={
            "drill_fault_scene": scene,
            "drill_id": drill_id,
            "reason": reason,
            "note": f"drill_fault_scene={scene} drill_id={drill_id}",
        },
    )


def raise_if_accept_precommit_fault(
    *,
    idempotency_key: str | None = None,
    settings: Settings | None = None,
) -> None:
    """DRILL-F7：受理短事务 **commit 前** 强制失败。"""
    if not is_accept_precommit_fault_active(settings):
        return
    record_drill_fault("accept_precommit", reason="accept_precommit")
    details: dict[str, object] = {
        "drill_fault_scene": "accept_precommit",
        "drill_id": "DRILL-F7",
    }
    if idempotency_key:
        # 脱敏：仅长度＋前缀，禁完整键入日志／指标
        stripped = idempotency_key.strip()
        details["idempotency_key_prefix"] = stripped[:8]
        details["idempotency_key_len"] = len(stripped)
    raise AppError(
        code="DRILL_ACCEPT_PRECOMMIT",
        message="drill fault: accept_precommit (IMP-15b／DRILL-F7)",
        status_code=503,
        details=details,
    )


def raise_if_accept_postcommit_lost_fault(
    *,
    run_id: str | None = None,
    idempotency_key: str | None = None,
    settings: Settings | None = None,
) -> None:
    """DRILL-F8：受理 **已 commit** 后、返回成功体前模拟「响应丢失」。

    禁放在 commit 前（否则与 F7 假绿／权威未落）。同键再请求须取回原 Run。
    """
    if not is_accept_postcommit_lost_fault_active(settings):
        return
    record_drill_fault("accept_postcommit_lost", reason="accept_postcommit_lost")
    details: dict[str, object] = {
        "drill_fault_scene": "accept_postcommit_lost",
        "drill_id": "DRILL-F8",
    }
    if run_id:
        details["run_id_prefix"] = str(run_id).strip()[:12]
    if idempotency_key:
        stripped = idempotency_key.strip()
        details["idempotency_key_prefix"] = stripped[:8]
        details["idempotency_key_len"] = len(stripped)
    raise AppError(
        code="DRILL_ACCEPT_POSTCOMMIT_LOST",
        message="drill fault: accept_postcommit_lost (IMP-16b／DRILL-F8)",
        status_code=503,
        details=details,
    )


def raise_if_help_reply_fault(
    *,
    run_id: str | None = None,
    settings: Settings | None = None,
) -> None:
    """DRILL-F9：Help 业务事实已落后，**回复／解释**路径强制失败。

    诚实注：完整 Help Command 持久化尚未独立落库；当前可证注入点为
    ``explicit_help`` 图内 ``reply_node``（``help_node`` 已记 receipt 之后）。
    勿把注入放进 Help 提交事务内部冒充「已提交」。
    """
    if not is_help_reply_fault_active(settings):
        return
    record_drill_fault("help_reply", reason="help_reply")
    details: dict[str, object] = {
        "drill_fault_scene": "help_reply",
        "drill_id": "DRILL-F9",
    }
    if run_id:
        details["run_id_prefix"] = str(run_id).strip()[:12]
    raise AppError(
        code="DRILL_HELP_REPLY",
        message="drill fault: help_reply (IMP-15b／DRILL-F9)",
        status_code=503,
        details=details,
    )


def raise_if_journal_write_fault(
    *,
    run_id: str | None = None,
    attempt_no: int | None = None,
    settings: Settings | None = None,
) -> None:
    """DRILL-F10：journal／增量追加 **写路径** 强制失败。

    须挂在 append／flush 权威写之前（或写失败分支）；禁放在仅内存缓冲未写库路径。
    与 ``ckpt_write``（F1-c）分离。
    """
    if not is_journal_write_fault_active(settings):
        return
    record_drill_fault("journal_write", reason="journal_write")
    details: dict[str, object] = {
        "drill_fault_scene": "journal_write",
        "drill_id": "DRILL-F10",
    }
    if run_id:
        details["run_id_prefix"] = str(run_id).strip()[:12]
    if attempt_no is not None:
        details["attempt_no"] = attempt_no
    raise AppError(
        code="DRILL_JOURNAL_WRITE",
        message="drill fault: journal_write (IMP-16b／DRILL-F10)",
        status_code=503,
        details=details,
    )


def raise_if_ckpt_write_fault(
    *,
    run_id: str | None = None,
    attempt_no: int | None = None,
    settings: Settings | None = None,
) -> None:
    """DRILL-F1-c：权威 journal／Run **已提交之后**，ckpt 写路径强制失败。

    注入点必须在 ``finalize_run``（权威）之后；禁止在图中途 ckpt 失败冒充
    （否则权威未落却勾选 MAP-07）。失败码须被 drain **禁止**二次 finalize／生成。
    """
    if not is_ckpt_write_fault_active(settings):
        return
    record_drill_fault("ckpt_write", reason="ckpt_write")
    details: dict[str, object] = {
        "drill_fault_scene": "ckpt_write",
        "drill_id": "DRILL-F1-c",
    }
    if run_id:
        details["run_id_prefix"] = str(run_id).strip()[:12]
    if attempt_no is not None:
        details["attempt_no"] = attempt_no
    raise AppError(
        code="DRILL_CKPT_WRITE",
        message="drill fault: ckpt_write (IMP-15b／DRILL-F1-c)",
        status_code=503,
        details=details,
    )


def raise_if_worker_crash_fault(
    *,
    run_id: str | None = None,
    attempt_no: int | None = None,
    settings: Settings | None = None,
) -> None:
    """DRILL-F1-a：Run **执行中**（已 claim）强制中断，使租约可回收。

    正式取值 ``worker_crash``（不用 ``lease_reclaim``）。禁「只杀即失败」冒充恢复——
    调用方须走出 reclaim → 新 attempt 再跑可测路径。
    """
    if not is_worker_crash_fault_active(settings):
        return
    record_drill_fault("worker_crash", reason="worker_crash")
    details: dict[str, object] = {
        "drill_fault_scene": "worker_crash",
        "drill_id": "DRILL-F1-a",
    }
    if run_id:
        details["run_id_prefix"] = str(run_id).strip()[:12]
    if attempt_no is not None:
        details["attempt_no"] = attempt_no
    raise AppError(
        code="DRILL_WORKER_CRASH",
        message="drill fault: worker_crash (IMP-16b／DRILL-F1-a)",
        status_code=503,
        details=details,
    )


def is_ckpt_write_drill_error(exc: BaseException) -> bool:
    """Drain／worker：ckpt 演练失败不得触发二次 Commit／finalize。"""
    return isinstance(exc, AppError) and exc.code == "DRILL_CKPT_WRITE"


def is_journal_write_drill_error(exc: BaseException) -> bool:
    """Drain：journal 写失败须中止裸片段续发／勿 silent 吞掉。"""
    return isinstance(exc, AppError) and exc.code == "DRILL_JOURNAL_WRITE"


def is_worker_crash_drill_error(exc: BaseException) -> bool:
    """Drain：执行中断后须 reclaim→新 attempt，禁 _best_effort_fail 冒充恢复。"""
    return isinstance(exc, AppError) and exc.code == "DRILL_WORKER_CRASH"


def is_ckpt_incompat_drill_error(exc: BaseException) -> bool:
    """Drain：ckpt 不兼容须安全失败；禁静默新图解旧 State。"""
    return isinstance(exc, AppError) and exc.code == "DRILL_CKPT_INCOMPAT"


def force_sse_disconnect_if_active(
    *,
    thread_id: str | None = None,
    after_seq: int | None = None,
    settings: Settings | None = None,
) -> bool:
    """DRILL-F3：SSE 推送路径强制断流（关页等价）。

    返回 True → 调用方须 ``return`` 结束 generator；**禁止**在此调用 cancel。
    Run 权威继续；重进靠 snapshot＋``after_seq`` 游标。
    """
    if not is_sse_disconnect_fault_active(settings):
        return False
    record_drill_fault("sse_disconnect", reason="sse_disconnect")
    extras: dict[str, object] = {
        "drill_fault_scene": "sse_disconnect",
        "drill_id": "DRILL-F3",
        "note": "sse_disconnect_does_not_cancel",
    }
    if thread_id:
        extras["thread_id_prefix"] = str(thread_id).strip()[:12]
    if after_seq is not None:
        extras["after_seq"] = after_seq
    logger.warning("drill_sse_disconnect", extra=extras)
    return True


def raise_if_ckpt_incompat_fault(
    *,
    run_id: str | None = None,
    graph_version: str | None = None,
    settings: Settings | None = None,
) -> None:
    """DRILL-F11：checkpoint／图版本 **load／恢复** 不兼容 → 安全失败。

    挂在 load 后、invoke 前；**≠** ``ckpt_write``（权威后写失败／F1-c）。
    禁止静默用新图解释旧 State 续跑。
    """
    if not is_ckpt_incompat_fault_active(settings):
        return
    record_drill_fault("ckpt_incompat", reason="ckpt_incompat")
    details: dict[str, object] = {
        "drill_fault_scene": "ckpt_incompat",
        "drill_id": "DRILL-F11",
        "note": "refuse_silent_new_graph_on_old_state",
    }
    if run_id:
        details["run_id_prefix"] = str(run_id).strip()[:12]
    if graph_version:
        details["graph_version"] = graph_version
    raise AppError(
        code="DRILL_CKPT_INCOMPAT",
        message="drill fault: ckpt_incompat (IMP-17b／DRILL-F11)",
        status_code=503,
        details=details,
    )


def force_tool_unknown_after_dispatch_if_active(
    *,
    run_id: str | None = None,
    action_id: str | None = None,
    execution_token: str | None = None,
    settings: Settings | None = None,
) -> bool:
    """DRILL-F1-b／MAP-06：派发成功后、结果 ingest 前强制「结果未知」。

    返回 True → 调用方须进入可观察**对账中**并**禁止盲目重派**（吞回执／超时不可见）。
    不抛失败冒充「未派发」；脱敏：仅 token 前缀＋长度。
    """
    if not is_tool_unknown_fault_active(settings):
        return False
    record_drill_fault("tool_unknown", reason="tool_unknown")
    extras: dict[str, object] = {
        "drill_fault_scene": "tool_unknown",
        "drill_id": "DRILL-F1-b",
        "note": "enter_reconciling_no_blind_redispatch",
    }
    if run_id:
        extras["run_id_prefix"] = str(run_id).strip()[:12]
    if action_id:
        extras["action_id_prefix"] = str(action_id).strip()[:12]
    if execution_token:
        stripped = str(execution_token).strip()
        extras["execution_token_prefix"] = stripped[:8]
        extras["execution_token_len"] = len(stripped)
    logger.warning("drill_tool_unknown", extra=extras)
    return True


def mark_late_tool_result_archive_if_active(
    *,
    run_id: str | None = None,
    action_id: str | None = None,
    receipt_id: str | None = None,
    execution_token: str | None = None,
    settings: Settings | None = None,
) -> bool:
    """DRILL-SEC-3／MAP-06：合法迟到归档路径武装观测（≠ 迫使失败）。

    返回 True 表示本波场景已武装并记入观测；调用方仍只走 SB-08a 收据面。
    """
    if not is_late_tool_result_fault_active(settings):
        return False
    record_drill_fault("late_tool_result", reason="late_tool_result")
    extras: dict[str, object] = {
        "drill_fault_scene": "late_tool_result",
        "drill_id": "DRILL-SEC-3",
        "note": "archive_only_no_execute",
    }
    if run_id:
        extras["run_id_prefix"] = str(run_id).strip()[:12]
    if action_id:
        extras["action_id_prefix"] = str(action_id).strip()[:12]
    if receipt_id:
        extras["receipt_id_prefix"] = str(receipt_id).strip()[:12]
    if execution_token:
        stripped = str(execution_token).strip()
        extras["execution_token_prefix"] = stripped[:8]
        extras["execution_token_len"] = len(stripped)
    logger.warning("drill_late_tool_result", extra=extras)
    return True


def refresh_run_after_stop_race_window(
    get_run: Callable[[str], _TRun | None],
    *,
    run_id: str,
    settings: Settings | None = None,
) -> _TRun | None:
    """DRILL-F12：finalize 首读 status 后插入竞态窗，再读一次做 CAS。

    测侧经 ``set_stop_race_mid_hook_for_tests`` 在窗内登记 cancel；
    **不**削弱 fencing／冻检。返回再读后的 run（可能已 ``cancel_requested``）。
    """
    if not is_stop_race_fault_active(settings):
        return get_run(run_id)
    record_drill_fault("stop_race", reason="stop_race")
    hook = _stop_race_mid_hook
    if hook is not None:
        hook()
    refreshed = get_run(run_id)
    logger.warning(
        "drill_stop_race_window",
        extra={
            "drill_fault_scene": "stop_race",
            "drill_id": "DRILL-F12",
            "run_id_prefix": str(run_id).strip()[:12],
            "status_after": getattr(refreshed, "status", None),
        },
    )
    return refreshed


def log_armed_if_active(settings: Settings | None = None) -> None:
    """Startup once：武装日志（api／worker lifespan）。"""
    mode = get_effective_drill_fault_mode(settings)
    if mode == "off":
        return
    scene: DrillFaultScene = mode
    logger.warning(
        "map_drill_fault_armed",
        extra={
            "la_drill_fault": mode,
            "drill_fault_scene": scene,
            "drill_id": drill_id_for_scene(scene),
            "note": "local-like only; orthogonal to LA_DRILL_REDIS_FAULT",
        },
    )


def set_drill_fault_mode_for_tests(mode: DrillFaultMode | None) -> None:
    """Tests only: force effective mode（绕过 APP_ENV 限制时请传已解析模式）。"""
    global _override_mode
    _override_mode = mode


def set_stop_race_mid_hook_for_tests(hook: Callable[[], None] | None) -> None:
    """Tests only：F12 竞态窗内执行（通常登记 cancel_requested）。"""
    global _stop_race_mid_hook
    _stop_race_mid_hook = hook


def reset_drill_fault_for_tests() -> None:
    set_drill_fault_mode_for_tests(None)
    set_stop_race_mid_hook_for_tests(None)
