"""Assessment helpers — can_do rules (T5.1) + Judge mastery gate (T5.2)."""

from __future__ import annotations

import secrets

from app.core.evidence import EvidenceStore, get_evidence_store
from app.domain.assessment.engine import (
    cannot_override_with_model,
    evaluate_can_do,
    resolve_check_passed,
)
from app.domain.assessment.judge import (
    evaluate_judge,
    gate_error_code,
    judge_allows_provisional_evidence,
)
from app.domain.assessment.models import (
    ACTION_ASK_FOLLOWUP,
    ERROR_MASTERY_LOW_CONFIDENCE,
    EvidenceCandidate,
    JudgeInput,
    JudgeMasteryGateResult,
    JudgeOutput,
    ModelSuggestion,
    RuleEvalInput,
    RuleVerdict,
)


def new_evidence_id() -> str:
    return f"evc_{secrets.token_urlsafe(12)}"


def maybe_write_can_do_evidence(
    *,
    verdict: RuleVerdict,
    user_id: str,
    source_event: str,
    evidence_store: EvidenceStore | None = None,
    practice_run_id: str | None = None,
    practice_id: str | None = None,
    thread_id: str | None = None,
    goal_id: str | None = None,
    node_id: str | None = None,
) -> EvidenceCandidate | None:
    """Write provisional can_do candidate only when rules passed. Never mastery."""
    if not verdict.passed:
        return None
    store = evidence_store or get_evidence_store()
    candidate = EvidenceCandidate(
        id=new_evidence_id(),
        layer="can_do",
        status="provisional",
        source_event=source_event,
        practice_run_id=practice_run_id,
        practice_id=practice_id,
        thread_id=thread_id,
        goal_id=goal_id,
        node_id=node_id,
        user_id=user_id,
        reason_codes=verdict.reason_codes,
    )
    return store.put(candidate)


def maybe_write_judge_evidence(
    *,
    output: JudgeOutput,
    user_id: str,
    source_event: str,
    evidence_store: EvidenceStore | None = None,
    practice_run_id: str | None = None,
    practice_id: str | None = None,
    thread_id: str | None = None,
    goal_id: str | None = None,
    node_id: str | None = None,
) -> EvidenceCandidate | None:
    """Write provisional explain/transfer candidate only when gate allows.

    Never sets mastered; algorithm_version stays evidence_weight_v0.
    """
    if not judge_allows_provisional_evidence(output):
        return None
    store = evidence_store or get_evidence_store()
    candidate = EvidenceCandidate(
        id=new_evidence_id(),
        layer=output.layer,
        status="provisional",
        source_event=source_event,
        practice_run_id=practice_run_id,
        practice_id=practice_id,
        thread_id=thread_id,
        goal_id=goal_id,
        node_id=node_id,
        user_id=user_id,
        rubric_criterion_id=output.layer,
        reason_codes=output.reason_codes,
        rubric_version=output.rubric_version,
        confidence=output.confidence,
        dimension_scores=output.dimension_scores,
        evidence_refs=output.evidence_refs,
        recommended_action=output.recommended_action,
    )
    return store.put(candidate)


def apply_judge_for_mastery(
    judge_input: JudgeInput,
    *,
    user_id: str,
    source_event: str = "classroom.judge_result",
    evidence_store: EvidenceStore | None = None,
    practice_run_id: str | None = None,
    practice_id: str | None = None,
    thread_id: str | None = None,
    goal_id: str | None = None,
    node_id: str | None = None,
) -> JudgeMasteryGateResult:
    """Run Judge + hard gates. Never grants mastery (T5.3).

    Low confidence → ``error_code=MASTERY_LOW_CONFIDENCE`` and
    ``recommended_action=ask_targeted_followup``; no evidence candidate.
    """
    output = evaluate_judge(judge_input)
    error = gate_error_code(output)

    # Explicit: low confidence always maps to the public error code.
    if error == ERROR_MASTERY_LOW_CONFIDENCE:
        if output.recommended_action != ACTION_ASK_FOLLOWUP:
            output = JudgeOutput(
                rubric_version=output.rubric_version,
                dimension_scores=output.dimension_scores,
                evidence_refs=output.evidence_refs,
                reason_codes=output.reason_codes,
                confidence=output.confidence,
                recommended_action=ACTION_ASK_FOLLOWUP,
                layer=output.layer,
            )
        return JudgeMasteryGateResult(
            judge_output=output,
            mastery_granted=False,
            evidence_written=False,
            evidence_candidate=None,
            error_code=ERROR_MASTERY_LOW_CONFIDENCE,
            gate_passed=False,
        )

    candidate = maybe_write_judge_evidence(
        output=output,
        user_id=user_id,
        source_event=source_event,
        evidence_store=evidence_store,
        practice_run_id=practice_run_id,
        practice_id=practice_id,
        thread_id=thread_id,
        goal_id=goal_id,
        node_id=node_id,
    )
    return JudgeMasteryGateResult(
        judge_output=output,
        mastery_granted=False,
        evidence_written=candidate is not None,
        evidence_candidate=candidate,
        error_code=None if candidate is not None else error,
        gate_passed=candidate is not None,
    )


__all__ = [
    "EvidenceCandidate",
    "JudgeInput",
    "JudgeMasteryGateResult",
    "JudgeOutput",
    "ModelSuggestion",
    "RuleEvalInput",
    "RuleVerdict",
    "apply_judge_for_mastery",
    "cannot_override_with_model",
    "evaluate_can_do",
    "maybe_write_can_do_evidence",
    "maybe_write_judge_evidence",
    "new_evidence_id",
    "resolve_check_passed",
]
