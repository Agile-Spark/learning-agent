"""Redis 双轨演练注入（IMP-10a／DRILL-F2a·F2b）— **唯一**开关模块。

``LA_DRILL_REDIS_FAULT=off|notify|session``

门禁（云舟）：
- ``APP_ENV`` ∈ local／development／dev／test → 可挂接
- ``APP_ENV`` ∈ production／prod → 非 ``off`` **拒启**（Settings）
- 其余（含 staging）→ 非 ``off`` **忽略**（effective=off）+ 警告日志

观测：``redis_fault_domain=N|S``；禁单一 ``redis_down``；禁整 Redis 停冒充 F2a。
玄武接 session／notify／SSE 时只调本模块，勿另造开关。
"""

from __future__ import annotations

from typing import Literal

from app.core.config import LOCAL_LIKE_ENVS, PRODUCTION_ENVS, Settings, get_settings
from app.core.logging import get_logger
from app.core.metrics import observe_redis_fault

logger = get_logger("learningagent.redis_fault")

RedisFaultMode = Literal["off", "notify", "session"]
RedisFaultDomain = Literal["N", "S"]

_VALID_MODES: frozenset[str] = frozenset({"off", "notify", "session"})

# Test override; None → read Settings.
_override_mode: RedisFaultMode | None = None


def normalize_drill_mode(raw: object, *, strict: bool = False) -> RedisFaultMode:
    """Parse raw env value. ``strict=True`` raises on unknown（Settings 启动门禁）。"""
    if raw is None:
        return "off"
    if not isinstance(raw, str):
        if strict:
            msg = f"LA_DRILL_REDIS_FAULT must be a string; got {type(raw).__name__}"
            raise ValueError(msg)
        return "off"
    text = raw.strip().lower() or "off"
    if text in _VALID_MODES:
        return text  # type: ignore[return-value]
    if strict:
        msg = (
            "LA_DRILL_REDIS_FAULT must be one of "
            f"{sorted(_VALID_MODES)}; got {raw!r}"
        )
        raise ValueError(msg)
    return "off"


def resolve_effective_mode(
    *,
    configured: RedisFaultMode | str = "off",
    app_env: str,
) -> RedisFaultMode:
    """Return active mode after env gate（不含 production 拒启——由 Settings 抛）。"""
    mode = normalize_drill_mode(configured)
    env = (app_env or "").strip().lower()
    if mode == "off":
        return "off"
    if env in LOCAL_LIKE_ENVS:
        return mode
    if env in PRODUCTION_ENVS:
        # Should not reach here if Settings gate ran; keep fail-closed.
        msg = (
            f"LA_DRILL_REDIS_FAULT={mode!r} cannot be armed when "
            f"APP_ENV={env!r}; refusing to start"
        )
        raise ValueError(msg)
    logger.warning(
        "redis_drill_fault_ignored",
        extra={
            "configured": mode,
            "app_env": env,
            "note": (
                "LA_DRILL_REDIS_FAULT ignored outside local/dev/test; "
                "staging default off"
            ),
        },
    )
    return "off"


def get_effective_redis_fault_mode(
    settings: Settings | None = None,
) -> RedisFaultMode:
    if _override_mode is not None:
        return _override_mode
    cfg = settings or get_settings()
    return resolve_effective_mode(
        configured=cfg.la_drill_redis_fault,
        app_env=cfg.app_env,
    )


def is_notify_fault_active(settings: Settings | None = None) -> bool:
    return get_effective_redis_fault_mode(settings) == "notify"


def is_session_fault_active(settings: Settings | None = None) -> bool:
    return get_effective_redis_fault_mode(settings) == "session"


def fault_domain_for_mode(mode: RedisFaultMode) -> RedisFaultDomain | None:
    if mode == "notify":
        return "N"
    if mode == "session":
        return "S"
    return None


def current_fault_domain(
    settings: Settings | None = None,
) -> RedisFaultDomain | None:
    return fault_domain_for_mode(get_effective_redis_fault_mode(settings))


def record_redis_fault(
    domain: RedisFaultDomain,
    *,
    reason: str,
) -> None:
    """Scrapable label ``redis_fault_domain=N|S`` via metric + structured log."""
    observe_redis_fault(domain=domain, reason=reason)
    logger.warning(
        "redis_fault_domain_event",
        extra={
            "redis_fault_domain": domain,
            "reason": reason,
            "note": f"redis_fault_domain={domain}",
        },
    )


def log_armed_if_active(settings: Settings | None = None) -> None:
    """Startup once：武装日志（api／worker lifespan）。"""
    mode = get_effective_redis_fault_mode(settings)
    if mode == "off":
        return
    domain = fault_domain_for_mode(mode)
    logger.warning(
        "redis_drill_fault_armed",
        extra={
            "la_drill_redis_fault": mode,
            "redis_fault_domain": domain or "",
            "note": "local-like only; never stop whole Redis for F2a",
        },
    )


def set_redis_fault_mode_for_tests(mode: RedisFaultMode | None) -> None:
    """Tests only: force effective mode（绕过 APP_ENV 限制时请传已解析模式）。"""
    global _override_mode
    _override_mode = mode


def reset_redis_fault_for_tests() -> None:
    set_redis_fault_mode_for_tests(None)
