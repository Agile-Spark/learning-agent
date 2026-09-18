"""Fake model gateway — deterministic JSON, no network / secrets (T4.1)."""

from __future__ import annotations

import secrets
from typing import Any

from app.ports.model_gateway import (
    ModelGateway,
    ModelRequest,
    ModelResponse,
    PromptRef,
    TokenUsage,
)

ALLOWED_FAKE_POLICIES = frozenset(
    {
        "teaching_decision_v0_fake",
        "teaching_reply_v0_fake",
        "judge_v0_fake",
        "profile_chat_v0_fake",
        # Legacy mock id still accepted under MODE=fake only (CI compat).
        "profile_chat_v0_mock",
    }
)


class FakeModelGateway:
    """Fixed-rule teaching_decision / teaching_reply for CI and GRAPH-*."""

    def __init__(
        self,
        *,
        force_proposed_transition: str | None = None,
        force_action: str | None = None,
        force_intensity: str | None = None,
        force_dial: float | None = None,
        force_script_level: str | None = None,
    ) -> None:
        self._force_proposed_transition = force_proposed_transition
        self._force_action = force_action
        self._force_intensity = force_intensity
        self._force_dial = force_dial
        self._force_script_level = force_script_level

    def complete(self, request: ModelRequest) -> ModelResponse:
        policy = request.model_policy_ref
        if policy not in ALLOWED_FAKE_POLICIES and not policy.endswith("_fake"):
            raise RuntimeError(
                f"T4.1 forbids non-fake model_policy_ref={policy!r} in FakeModelGateway"
            )
        if request.role == "teaching_decision":
            return self._decision(request)
        if request.role == "teaching_reply":
            return self._reply(request)
        if request.role == "judge":
            return self._judge(request)
        if request.role == "profile_chat":
            return self._profile_chat(request)
        raise ValueError(f"unsupported model role: {request.role}")

    def _profile_chat(self, request: ModelRequest) -> ModelResponse:
        """Deterministic profile_chat for CI / MODE=fake (not a live success path)."""
        from app.domain.profile.suggested_updates import fake_extract_suggested_updates

        ctx = request.context
        user_message = str(
            (ctx.get("untrusted_user") or {}).get("message")
            or ctx.get("message")
            or ""
        )
        summary = ctx.get("learner_summary") or {}
        role_label = "learner"
        if isinstance(summary, dict):
            role_label = str(
                summary.get("role_label")
                or summary.get("preset")
                or role_label
            )
        preview = user_message[:120] + ("…" if len(user_message) > 120 else "")
        suggested = fake_extract_suggested_updates(user_message)
        structured: dict[str, Any] = {
            "assistant_message": (
                f"[fake] Got it — as a {role_label}, I'll note: 「{preview}」. "
                "What tech stack or learning preference should we capture next?"
            ),
            "content_format": "text/plain",
            "suggested_profile_updates": (
                suggested.to_dict() if suggested is not None else None
            ),
        }
        return ModelResponse(
            structured=structured,
            prompt_ref=PromptRef(id="profile_chat", version="0.3.0"),
            usage=TokenUsage(0, 0, 0),
            raw_model_ref="fake://profile_chat",
        )

    def _judge(self, request: ModelRequest) -> ModelResponse:
        """Structured Judge only — never returns chain-of-thought."""
        ctx = request.context
        injected = ctx.get("injected") or ctx.get("judge_injection") or {}
        layer = str(ctx.get("layer") or injected.get("layer") or "can_explain")
        rubric_version = str(
            injected.get("rubric_version")
            or ctx.get("rubric_version")
            or "rubric_t52_provisional"
        )
        confidence = injected.get("confidence")
        if confidence is None:
            confidence = 0.5
        scores = injected.get("dimension_scores") or {
            "can_do": "not_assessed",
            "can_explain": "not_assessed",
            "can_transfer": "not_assessed",
            layer: injected.get("score") or "partial",
        }
        structured: dict[str, Any] = {
            "rubric_version": rubric_version,
            "dimension_scores": scores,
            "evidence_refs": list(injected.get("evidence_refs") or ctx.get("evidence_refs") or []),
            "reason_codes": list(injected.get("reason_codes") or ["FAKE_JUDGE"]),
            "confidence": float(confidence),
            "recommended_action": str(
                injected.get("recommended_action") or "ask_targeted_followup"
            ),
            # Explicit: no thinking / CoT fields.
        }
        return ModelResponse(
            structured=structured,
            prompt_ref=PromptRef(id="judge_v0_fake", version="0.1.0"),
            usage=TokenUsage(0, 0, 0),
            raw_model_ref="fake://judge",
        )

    def _decision(self, request: ModelRequest) -> ModelResponse:
        ctx = request.context
        user_message = ctx.get("untrusted_user", {}).get("message")
        script = ctx.get("trusted_curriculum", {}).get("script_excerpt") or {}
        levels = script.get("levels") or {}
        active = str(script.get("active_level") or "L0")

        if user_message:
            proposed: str | None = "CHECKING"
            reasons = ["USER_ANSWER_RECEIVED"]
            action = "request_check"
        else:
            proposed = None
            reasons = ["FAKE_OPENING"]
            action = "ask_question"

        if self._force_proposed_transition is not None:
            proposed = self._force_proposed_transition
        if self._force_action is not None:
            action = self._force_action

        intensity = "hint"
        dial = 0.5
        script_level = active if active in levels else "L0"
        if self._force_intensity is not None:
            intensity = self._force_intensity
        if self._force_dial is not None:
            dial = float(self._force_dial)
        if self._force_script_level is not None:
            script_level = self._force_script_level

        structured: dict[str, Any] = {
            "decision_id": f"dec_{secrets.token_urlsafe(12)}",
            "action": action,
            "script_level": script_level,
            "intensity": intensity,
            "dial": dial,
            "reason_codes": reasons,
            "proposed_transition": proposed,
            "assessment_needed": bool(user_message),
        }
        return ModelResponse(
            structured=structured,
            prompt_ref=PromptRef(id="teaching_decision_v0_fake", version="0.1.0"),
            usage=TokenUsage(0, 0, 0),
            raw_model_ref="fake://teaching_decision",
        )

    def _reply(self, request: ModelRequest) -> ModelResponse:
        ctx = request.context
        committed = ctx.get("committed_decision") or {}
        script = ctx.get("trusted_curriculum", {}).get("script_excerpt") or {}
        levels = script.get("levels") or {}
        level = str(committed.get("script_level") or script.get("active_level") or "L0")
        l0 = str(levels.get("L0") or levels.get(level) or "")
        action = str(committed.get("action") or "ask_question")
        user_message = str((ctx.get("untrusted_user") or {}).get("message") or "")
        # Echo learner wording so Fake contracts can assert visible differences
        # (TRC-02 / TRC-03) without a live model.
        preview = user_message[:160] + ("…" if len(user_message) > 160 else "")
        learner_echo = f"「{preview}」" if preview else ""
        if action == "request_check":
            message = (
                f"收到你的回答{learner_echo}。我们先对照本节点目标检查一下。"
                f"（占位）{l0}"
            )
        else:
            base = l0 or "暂时无法生成回复，请重试"
            message = (
                f"针对你刚说的{learner_echo}：{base}" if learner_echo else base
            )

        # Reply must not rewrite committed intensity / dial / proposed_transition.
        structured = {
            "assistant_message": message,
            "content_format": "text/plain",
            "committed_intensity": committed.get("intensity"),
            "committed_dial": committed.get("dial"),
            "committed_proposed_transition": committed.get("proposed_transition"),
        }
        return ModelResponse(
            structured=structured,
            prompt_ref=PromptRef(id="teaching_reply", version="0.3.0"),
            usage=TokenUsage(0, 0, 0),
            raw_model_ref="fake://teaching_reply",
        )


# Protocol structural typing helper for injectors.
def as_model_gateway(gateway: FakeModelGateway) -> ModelGateway:
    return gateway
