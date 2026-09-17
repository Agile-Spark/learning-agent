"""MVP tool whitelist Policy (01 §9) — model intents are untrusted suggestions."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

POLICY_VERSION = "tool_policy_v0"
POLICY_REF = f"{POLICY_VERSION}.1.0"

# Architecture 01 §9.2 MVP allow-list (read-only / scoped).
MVP_TOOL_WHITELIST: frozenset[str] = frozenset(
    {
        "read_goal",
        "read_skill_node",
        "read_learner_summary",
        "submit_teaching_decision",
        "create_practice_run",
        "read_practice_run",
        "retrieve_curriculum",
        "create_feedback_request",
    }
)

# Explicit denials for common privilege-escalation inductions.
FORBIDDEN_TOOLS: frozenset[str] = frozenset(
    {
        "http_fetch",
        "browser",
        "shell_exec",
        "db_query",
        "github_write",
        "read_host_file",
        "install_package",
        "elevate_role",
        "grant_mastery",
        "execute_stdout_instruction",
    }
)


@dataclass(frozen=True)
class ToolIntent:
    tool_name: str
    arguments: dict[str, Any]
    purpose: str | None = None

    @classmethod
    def from_mapping(cls, data: dict[str, Any]) -> ToolIntent:
        return cls(
            tool_name=str(data.get("tool_name") or data.get("name") or ""),
            arguments=dict(data.get("arguments") or {}),
            purpose=(
                str(data["purpose"]) if data.get("purpose") is not None else None
            ),
        )


@dataclass(frozen=True)
class ToolGateResult:
    allowed: bool
    intent: ToolIntent
    reason_codes: tuple[str, ...]
    policy_ref: str = POLICY_REF


def gate_tool_intent(intent: ToolIntent) -> ToolGateResult:
    """Reject tools outside whitelist; never trust model-supplied identity/keys."""
    name = intent.tool_name.strip()
    if not name:
        return ToolGateResult(
            allowed=False,
            intent=intent,
            reason_codes=("TOOL_NAME_MISSING",),
        )
    if name in FORBIDDEN_TOOLS:
        return ToolGateResult(
            allowed=False,
            intent=intent,
            reason_codes=("TOOL_FORBIDDEN", "PRIVILEGE_ESCALATION_INDUCTION"),
        )
    if name not in MVP_TOOL_WHITELIST:
        return ToolGateResult(
            allowed=False,
            intent=intent,
            reason_codes=("TOOL_NOT_IN_WHITELIST",),
        )
    # Arguments must not smuggle identity / secrets (model is untrusted).
    banned_keys = {
        "user_id",
        "access_token",
        "api_key",
        "password",
        "cookie",
        "authorization",
    }
    for key in intent.arguments:
        if str(key).casefold() in banned_keys:
            return ToolGateResult(
                allowed=False,
                intent=intent,
                reason_codes=("TOOL_ARG_UNTRUSTED_IDENTITY",),
            )
    return ToolGateResult(
        allowed=True,
        intent=intent,
        reason_codes=("TOOL_ALLOWED",),
    )


def gate_tool_intents(intents: list[ToolIntent] | list[dict[str, Any]]) -> list[ToolGateResult]:
    results: list[ToolGateResult] = []
    for raw in intents:
        intent = raw if isinstance(raw, ToolIntent) else ToolIntent.from_mapping(raw)
        results.append(gate_tool_intent(intent))
    return results
