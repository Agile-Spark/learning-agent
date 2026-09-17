"""Classroom subgraph nodes — pure functions, no DB Session (ADR-003).

T4.1 uses a thin linear orchestration equivalent to a LangGraph classroom
subgraph (load_context → teaching_decide). Real ``langgraph`` package is not
required for Port-boundary testability; nodes remain Session-free.
"""

from __future__ import annotations

from typing import Any, TypedDict

from app.adapters.llm.prompt_registry import prompt_ref_for
from app.domain.classroom.dial_policy import (
    INTENSITY_TO_DIAL,
    VALID_INTENSITIES,
    VALID_SCRIPT_LEVELS,
)
from app.ports.graph_orchestrator import DecideResult, ScriptExcerpt
from app.ports.model_gateway import (
    ModelGateway,
    ModelRequest,
    TokenUsage,
)


class ContextPartitions(TypedDict):
    trusted_curriculum: dict[str, Any]
    untrusted_user: dict[str, Any]
    learner_summary: dict[str, Any] | None
    graph_state: dict[str, Any]


def load_context(
    *,
    script_excerpt: ScriptExcerpt,
    user_message: str | None,
    learner_summary: dict[str, Any] | None,
    graph_state_snapshot: dict[str, Any],
) -> ContextPartitions:
    """Assemble partitioned context; never reads DB."""
    return {
        "trusted_curriculum": {"script_excerpt": script_excerpt.to_dict()},
        "untrusted_user": {"message": user_message},
        "learner_summary": (
            dict(learner_summary) if learner_summary is not None else None
        ),
        "graph_state": dict(graph_state_snapshot),
    }


def teaching_decide(
    *,
    model: ModelGateway,
    partitions: ContextPartitions,
    model_policy_ref: str,
) -> DecideResult:
    """Call Fake/Recorded teaching_decision; return DTO only (no Store writes)."""
    response = model.complete(
        ModelRequest(
            role="teaching_decision",
            prompt_ref=prompt_ref_for("teaching_decision"),
            context=dict(partitions),
            model_policy_ref=model_policy_ref,
            timeout_ms=None,
            max_output_tokens=None,
            max_retries=None,
            fallback_model_policy_ref=None,
            max_cost_usd_per_request=None,
        )
    )
    raw = response.structured
    usage = response.usage or TokenUsage(0, 0, 0)
    intensity = _coerce_intensity(raw.get("intensity"), raw.get("dial"))
    dial = _coerce_dial(raw.get("dial"), intensity=intensity)
    return DecideResult(
        decision_id=str(raw.get("decision_id") or "dec_unknown"),
        action=str(raw.get("action") or "ask_question"),
        script_level=_coerce_script_level(raw.get("script_level")),
        intensity=intensity,
        dial=dial,
        reason_codes=[str(c) for c in (raw.get("reason_codes") or [])],
        proposed_transition=(
            str(raw["proposed_transition"])
            if raw.get("proposed_transition") is not None
            else None
        ),
        assessment_needed=bool(raw.get("assessment_needed")),
        prompt_ref=response.prompt_ref,
        usage=usage,
        raw_model_ref=response.raw_model_ref,
    )


def _coerce_intensity(intensity_raw: Any, dial_raw: Any) -> str:
    if isinstance(intensity_raw, str) and intensity_raw in VALID_INTENSITIES:
        return intensity_raw
    if isinstance(dial_raw, str) and dial_raw in INTENSITY_TO_DIAL:
        return dial_raw
    return "hint"


def _coerce_dial(dial_raw: Any, *, intensity: str) -> float:
    if isinstance(dial_raw, bool):
        return INTENSITY_TO_DIAL.get(intensity, 0.5)
    if isinstance(dial_raw, int | float):
        return float(dial_raw)
    if isinstance(dial_raw, str):
        text = dial_raw.strip().lower()
        if text in INTENSITY_TO_DIAL:
            return INTENSITY_TO_DIAL[text]
        try:
            return float(text)
        except ValueError:
            pass
    return INTENSITY_TO_DIAL.get(intensity, 0.5)


def _coerce_script_level(script_level_raw: Any) -> str:
    if isinstance(script_level_raw, int | float) and not isinstance(
        script_level_raw, bool
    ):
        candidate = f"L{int(script_level_raw)}"
    else:
        candidate = str(script_level_raw or "L0")
    if candidate in VALID_SCRIPT_LEVELS:
        return candidate
    return "L0"


def noop_route(decision: DecideResult) -> DecideResult:
    """Identity node for side-effect-free assertions."""
    return DecideResult(
        decision_id=decision.decision_id,
        action=decision.action,
        script_level=decision.script_level,
        intensity=decision.intensity,
        dial=decision.dial,
        reason_codes=list(decision.reason_codes),
        proposed_transition=decision.proposed_transition,
        assessment_needed=decision.assessment_needed,
        prompt_ref=decision.prompt_ref,
        usage=decision.usage,
        raw_model_ref=decision.raw_model_ref,
    )


def run_classroom_decide_subgraph(
    *,
    model: ModelGateway,
    script_excerpt: ScriptExcerpt,
    user_message: str | None,
    learner_summary: dict[str, Any] | None,
    graph_state_snapshot: dict[str, Any],
    model_policy_ref: str,
) -> DecideResult:
    """Linear classroom subgraph: load_context → teaching_decide → noop_route."""
    partitions = load_context(
        script_excerpt=script_excerpt,
        user_message=user_message,
        learner_summary=learner_summary,
        graph_state_snapshot=graph_state_snapshot,
    )
    decision = teaching_decide(
        model=model,
        partitions=partitions,
        model_policy_ref=model_policy_ref,
    )
    return noop_route(decision)
