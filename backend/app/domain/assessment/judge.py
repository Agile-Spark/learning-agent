"""Explain / transfer Judge engine (architecture 01 §7.1–7.3; T5.2).

Hard gates:
- confidence < T_e (or invalid) → no provisional evidence, no mastery
- missing evidence / rule conflict → no mastery
- can_do rule failure cannot be overridden by Judge pass
- can_transfer requires independent transfer evidence
- never stores chain-of-thought
"""

from __future__ import annotations

import math
from typing import Any

from app.domain.assessment.engine import cannot_override_with_model
from app.domain.assessment.models import (
    ACTION_ACCEPT_PROVISIONAL,
    ACTION_ASK_FOLLOWUP,
    ACTION_REJECT_NO_MASTERY,
    ACTION_REJECT_TRANSFER_MISSING,
    CONFIDENCE_THRESHOLD_TE_PROVISIONAL,
    ERROR_MASTERY_LOW_CONFIDENCE,
    LAYER_CAN_DO,
    LAYER_CAN_EXPLAIN,
    LAYER_CAN_TRANSFER,
    REASON_DIMENSION_NOT_PASS,
    REASON_EVIDENCE_MISSING,
    REASON_JUDGE_PASS,
    REASON_LOW_CONFIDENCE,
    REASON_RULE_CONFLICT,
    REASON_RULE_PRIORITY,
    REASON_TRANSFER_EVIDENCE_MISSING,
    SCORE_FAIL,
    SCORE_NOT_ASSESSED,
    SCORE_PARTIAL,
    SCORE_PASS,
    TRANSFER_EVIDENCE_PREFIXES,
    VALID_DIMENSION_SCORES,
    JudgeInput,
    JudgeOutput,
    ModelSuggestion,
)


def is_confidence_valid(confidence: float | None) -> bool:
    if confidence is None:
        return False
    if isinstance(confidence, bool):
        return False
    try:
        value = float(confidence)
    except (TypeError, ValueError):
        return False
    return math.isfinite(value) and 0.0 <= value <= 1.0


def meets_confidence_threshold(
    confidence: float | None,
    *,
    threshold: float = CONFIDENCE_THRESHOLD_TE_PROVISIONAL,
) -> bool:
    if not is_confidence_valid(confidence):
        return False
    assert confidence is not None
    return confidence >= threshold


def has_independent_transfer_evidence(
    *,
    evidence_refs: tuple[str, ...],
    transfer_evidence_refs: tuple[str, ...],
) -> bool:
    """Transfer must not rely solely on can_do / can_explain reuse."""
    if transfer_evidence_refs:
        return True
    for ref in evidence_refs:
        lowered = ref.casefold()
        if any(lowered.startswith(prefix) for prefix in TRANSFER_EVIDENCE_PREFIXES):
            return True
    return False


def _normalize_scores(
    scores: tuple[tuple[str, str], ...],
) -> tuple[tuple[str, str], ...]:
    cleaned: list[tuple[str, str]] = []
    for key, raw in scores:
        value = str(raw).casefold().strip()
        if value in {"passed", "true", "ok"}:
            value = SCORE_PASS
        elif value in {"failed", "false"}:
            value = SCORE_FAIL
        if value not in VALID_DIMENSION_SCORES:
            value = SCORE_NOT_ASSESSED
        cleaned.append((str(key), value))
    return tuple(cleaned)


def _default_scores(layer: str, target_score: str) -> tuple[tuple[str, str], ...]:
    scores = {
        LAYER_CAN_DO: SCORE_NOT_ASSESSED,
        LAYER_CAN_EXPLAIN: SCORE_NOT_ASSESSED,
        LAYER_CAN_TRANSFER: SCORE_NOT_ASSESSED,
    }
    scores[layer] = target_score
    return tuple(scores.items())


def _heuristic_judge(judge_input: JudgeInput) -> JudgeOutput:
    """Deterministic offline Judge — no network, no CoT."""
    text = (judge_input.learner_response or "").strip()
    refs = judge_input.evidence_refs
    layer = judge_input.layer

    if not refs:
        return JudgeOutput(
            rubric_version=judge_input.rubric_version,
            dimension_scores=_default_scores(layer, SCORE_FAIL),
            evidence_refs=refs,
            reason_codes=(REASON_EVIDENCE_MISSING,),
            confidence=0.0,
            recommended_action=ACTION_REJECT_NO_MASTERY,
            layer=layer,
        )

    if not text:
        return JudgeOutput(
            rubric_version=judge_input.rubric_version,
            dimension_scores=_default_scores(layer, SCORE_FAIL),
            evidence_refs=refs,
            reason_codes=(REASON_DIMENSION_NOT_PASS, "EMPTY_RESPONSE"),
            confidence=0.2,
            recommended_action=ACTION_ASK_FOLLOWUP,
            layer=layer,
        )

    # Short / shallow answers → partial + below provisional T_e.
    if len(text) < 40:
        return JudgeOutput(
            rubric_version=judge_input.rubric_version,
            dimension_scores=_default_scores(layer, SCORE_PARTIAL),
            evidence_refs=refs,
            reason_codes=("RESPONSE_TOO_SHORT", REASON_LOW_CONFIDENCE),
            confidence=0.45,
            recommended_action=ACTION_ASK_FOLLOWUP,
            layer=layer,
        )

    if layer == LAYER_CAN_TRANSFER:
        if not has_independent_transfer_evidence(
            evidence_refs=refs,
            transfer_evidence_refs=judge_input.transfer_evidence_refs,
        ):
            return JudgeOutput(
                rubric_version=judge_input.rubric_version,
                dimension_scores=_default_scores(layer, SCORE_FAIL),
                evidence_refs=refs,
                reason_codes=(REASON_TRANSFER_EVIDENCE_MISSING,),
                confidence=0.55,
                recommended_action=ACTION_REJECT_TRANSFER_MISSING,
                layer=layer,
            )
        merged_refs = tuple(
            dict.fromkeys([*refs, *judge_input.transfer_evidence_refs])
        )
        return JudgeOutput(
            rubric_version=judge_input.rubric_version,
            dimension_scores=_default_scores(layer, SCORE_PASS),
            evidence_refs=merged_refs,
            reason_codes=(REASON_JUDGE_PASS,),
            confidence=0.82,
            recommended_action=ACTION_ACCEPT_PROVISIONAL,
            layer=layer,
        )

    return JudgeOutput(
        rubric_version=judge_input.rubric_version,
        dimension_scores=_default_scores(layer, SCORE_PASS),
        evidence_refs=refs,
        reason_codes=(REASON_JUDGE_PASS,),
        confidence=0.82,
        recommended_action=ACTION_ACCEPT_PROVISIONAL,
        layer=layer,
    )


def _from_injection(judge_input: JudgeInput) -> JudgeOutput:
    inj = judge_input.injection
    assert inj is not None
    refs = inj.evidence_refs or judge_input.evidence_refs
    if judge_input.transfer_evidence_refs:
        refs = tuple(dict.fromkeys([*refs, *judge_input.transfer_evidence_refs]))
    scores = inj.dimension_scores
    if not scores:
        scores = _default_scores(judge_input.layer, SCORE_NOT_ASSESSED)
    action = inj.recommended_action or ACTION_ASK_FOLLOWUP
    return JudgeOutput(
        rubric_version=judge_input.rubric_version,
        dimension_scores=_normalize_scores(scores),
        evidence_refs=refs,
        reason_codes=inj.reason_codes or (),
        confidence=inj.confidence,
        recommended_action=action,
        layer=judge_input.layer,
    )


def run_judge(judge_input: JudgeInput) -> JudgeOutput:
    """Produce structured Judge output for can_explain / can_transfer."""
    if judge_input.injection is not None:
        return _from_injection(judge_input)
    return _heuristic_judge(judge_input)


def explanation_judge(judge_input: JudgeInput) -> JudgeOutput:
    if judge_input.layer != LAYER_CAN_EXPLAIN:
        raise ValueError("explanation_judge requires layer=can_explain")
    return run_judge(judge_input)


def transfer_judge(judge_input: JudgeInput) -> JudgeOutput:
    if judge_input.layer != LAYER_CAN_TRANSFER:
        raise ValueError("transfer_judge requires layer=can_transfer")
    return run_judge(judge_input)


def _model_suggestion_from_output(output: JudgeOutput) -> ModelSuggestion:
    return ModelSuggestion(
        passed=output.score_for(output.layer) == SCORE_PASS,
        dimension_scores=output.dimension_scores,
        confidence=output.confidence,
        reason_codes=output.reason_codes,
    )


def apply_judge_gates(judge_input: JudgeInput, output: JudgeOutput) -> JudgeOutput:
    """Apply hard gates; may rewrite scores / actions / reason_codes.

    Does not write evidence or mastery — callers use application service.
    """
    layer = judge_input.layer
    refs = output.evidence_refs
    reasons = list(output.reason_codes)
    scores = dict(output.dimension_scores)
    confidence = output.confidence
    action = output.recommended_action

    # Gate: can_do rule priority (T5.1 coexistence) — same-round failure blocks Judge.
    if judge_input.can_do_verdict is not None and not judge_input.can_do_verdict.passed:
        suggestion = _model_suggestion_from_output(output)
        gated = cannot_override_with_model(judge_input.can_do_verdict, suggestion)
        scores[LAYER_CAN_DO] = SCORE_FAIL
        scores[layer] = SCORE_FAIL
        reasons = list(
            dict.fromkeys(
                [
                    *reasons,
                    *gated.reason_codes,
                    REASON_RULE_PRIORITY,
                    REASON_RULE_CONFLICT,
                ]
            )
        )
        return JudgeOutput(
            rubric_version=output.rubric_version,
            dimension_scores=tuple(scores.items()),
            evidence_refs=refs,
            reason_codes=tuple(reasons),
            confidence=confidence,
            recommended_action=ACTION_REJECT_NO_MASTERY,
            layer=layer,
        )

    # Gate: evidence missing.
    if not refs and not judge_input.transfer_evidence_refs:
        scores[layer] = SCORE_FAIL
        reasons = list(dict.fromkeys([*reasons, REASON_EVIDENCE_MISSING]))
        return JudgeOutput(
            rubric_version=output.rubric_version,
            dimension_scores=tuple(scores.items()),
            evidence_refs=refs,
            reason_codes=tuple(reasons),
            confidence=confidence if is_confidence_valid(confidence) else 0.0,
            recommended_action=ACTION_REJECT_NO_MASTERY,
            layer=layer,
        )

    # Gate: independent transfer evidence.
    if layer == LAYER_CAN_TRANSFER and scores.get(layer) == SCORE_PASS:
        if not has_independent_transfer_evidence(
            evidence_refs=refs,
            transfer_evidence_refs=judge_input.transfer_evidence_refs,
        ):
            scores[layer] = SCORE_FAIL
            reasons = list(
                dict.fromkeys([*reasons, REASON_TRANSFER_EVIDENCE_MISSING])
            )
            return JudgeOutput(
                rubric_version=output.rubric_version,
                dimension_scores=tuple(scores.items()),
                evidence_refs=refs,
                reason_codes=tuple(reasons),
                confidence=confidence,
                recommended_action=ACTION_REJECT_TRANSFER_MISSING,
                layer=layer,
            )

    # Gate: low / invalid confidence.
    if not meets_confidence_threshold(confidence):
        reasons = list(dict.fromkeys([*reasons, REASON_LOW_CONFIDENCE]))
        if scores.get(layer) == SCORE_PASS:
            # Do not treat low-confidence pass as authoritative skip driver.
            scores[layer] = SCORE_PARTIAL
        return JudgeOutput(
            rubric_version=output.rubric_version,
            dimension_scores=tuple(scores.items()),
            evidence_refs=refs,
            reason_codes=tuple(reasons),
            confidence=confidence,
            recommended_action=ACTION_ASK_FOLLOWUP,
            layer=layer,
        )

    # Gate: target dimension must be pass for provisional accept.
    if scores.get(layer) != SCORE_PASS:
        reasons = list(dict.fromkeys([*reasons, REASON_DIMENSION_NOT_PASS]))
        if action == ACTION_ACCEPT_PROVISIONAL:
            action = ACTION_ASK_FOLLOWUP
        return JudgeOutput(
            rubric_version=output.rubric_version,
            dimension_scores=tuple(scores.items()),
            evidence_refs=refs,
            reason_codes=tuple(reasons),
            confidence=confidence,
            recommended_action=action,
            layer=layer,
        )

    reasons = list(dict.fromkeys([*reasons, REASON_JUDGE_PASS]))
    return JudgeOutput(
        rubric_version=output.rubric_version,
        dimension_scores=tuple(scores.items()),
        evidence_refs=refs,
        reason_codes=tuple(reasons),
        confidence=confidence,
        recommended_action=ACTION_ACCEPT_PROVISIONAL,
        layer=layer,
    )


def evaluate_judge(judge_input: JudgeInput) -> JudgeOutput:
    """run_judge + hard gates (domain-only; no store writes)."""
    raw = run_judge(judge_input)
    return apply_judge_gates(judge_input, raw)


def gate_error_code(output: JudgeOutput) -> str | None:
    """Map gated output to API/business error code when mastery is refused."""
    if REASON_LOW_CONFIDENCE in output.reason_codes:
        return ERROR_MASTERY_LOW_CONFIDENCE
    if not meets_confidence_threshold(output.confidence):
        return ERROR_MASTERY_LOW_CONFIDENCE
    return None


def judge_allows_provisional_evidence(output: JudgeOutput) -> bool:
    """True only when high-confidence pass for the target layer."""
    if output.recommended_action != ACTION_ACCEPT_PROVISIONAL:
        return False
    if output.score_for(output.layer) != SCORE_PASS:
        return False
    if not meets_confidence_threshold(output.confidence):
        return False
    if REASON_RULE_PRIORITY in output.reason_codes:
        return False
    if REASON_RULE_CONFLICT in output.reason_codes:
        return False
    if REASON_EVIDENCE_MISSING in output.reason_codes:
        return False
    if REASON_TRANSFER_EVIDENCE_MISSING in output.reason_codes:
        return False
    return True


def judge_output_from_model_structured(
    structured: dict[str, Any],
    *,
    layer: str,
    default_rubric_version: str = "rubric_t52_provisional",
) -> JudgeOutput:
    """Parse Fake/Recorded model structured payload into JudgeOutput (no CoT)."""
    scores_raw = structured.get("dimension_scores") or {}
    scores: tuple[tuple[str, str], ...] = ()
    if isinstance(scores_raw, dict):
        scores = _normalize_scores(
            tuple((str(k), str(v)) for k, v in scores_raw.items())
        )
    if not scores:
        scores = _default_scores(layer, SCORE_NOT_ASSESSED)
    conf = structured.get("confidence")
    confidence: float | None
    try:
        confidence = float(conf) if conf is not None else None
    except (TypeError, ValueError):
        confidence = None
    return JudgeOutput(
        rubric_version=str(
            structured.get("rubric_version") or default_rubric_version
        ),
        dimension_scores=scores,
        evidence_refs=tuple(str(r) for r in (structured.get("evidence_refs") or [])),
        reason_codes=tuple(str(c) for c in (structured.get("reason_codes") or [])),
        confidence=confidence,
        recommended_action=str(
            structured.get("recommended_action") or ACTION_ASK_FOLLOWUP
        ),
        layer=layer,
    )
