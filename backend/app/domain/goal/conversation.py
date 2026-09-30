"""Goal conversation quota decisions derived from a persisted policy snapshot."""

from __future__ import annotations

from app.core.errors import AppError

RETRYABLE_GENERATION_ERRORS = frozenset(
    {
        "GOAL_AGENT_FAILED",
        "UPSTREAM_TIMEOUT",
        "UPSTREAM_MODEL_ERROR",
        "MODEL_OUTPUT_INVALID",
        "MODEL_OUTPUT_REJECTED",
        "MODEL_OUTPUT_TRUNCATED",
        "MODEL_CONTRACT_MISMATCH",
    }
)


def policy_limit(policy: dict[str, int | str] | None, field: str) -> int:
    if policy is None:
        raise AppError(
            code="QUOTA_RECONCILIATION_REQUIRED",
            message="Goal quota policy is unavailable",
            status_code=409,
        )
    value = policy.get(field)
    if isinstance(value, bool) or not isinstance(value, int) or value < 0:
        raise AppError(
            code="QUOTA_RECONCILIATION_REQUIRED",
            message="Goal quota policy is incomplete",
            status_code=409,
        )
    return value


def with_clarification_warning(
    message: str, policy: dict[str, int | str] | None, used: int
) -> str:
    warning_at = policy_limit(policy, "clarification_warning_at")
    if used < warning_at:
        return message
    remaining = max(0, policy_limit(policy, "clarification_limit") - used)
    notice = (
        f"剩余可交互次数：{remaining}。建议尽快确认目标；"
        "若符合预期，请点击“生成大纲”。"
    )
    return f"{message}\n\n{notice}" if message else notice
