"""evidence_weight_v0 projector — frozen, deterministic, replayable.

Authority ``mastered`` is granted only by three-layer AND (``layers_met``).
``score`` / ``W_eff`` are display/sort only — never a mastery grant threshold.
``skip_allowed`` is always False (``skip_mastered=OFF``).
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping, Sequence

from app.domain.assessment.models import (
    LAYER_CAN_DO,
    LAYER_CAN_EXPLAIN,
    LAYER_CAN_TRANSFER,
    REASON_EVIDENCE_MISSING,
    REASON_LOW_CONFIDENCE,
    REASON_RULE_CONFLICT,
    REASON_TRANSFER_EVIDENCE_MISSING,
    SCORE_FAIL,
    SCORE_NOT_ASSESSED,
    SCORE_PARTIAL,
    TRANSFER_EVIDENCE_PREFIXES,
)
from app.domain.mastery.models import (
    ALGORITHM_STATE,
    ALGORITHM_VERSION,
    ASSESSMENT_LAYERS,
    D_HINT,
    D_REPEAT,
    D_STALE_VERSION,
    DISPLAY_IN_PROGRESS,
    DISPLAY_MASTERED,
    DISPLAY_NEEDS_REVIEW,
    DISPLAY_NOT_STARTED,
    DISPLAY_PROVISIONAL,
    LAYER_WEIGHTS,
    STATUS_IN_PROGRESS,
    STATUS_MASTERED,
    STATUS_NEEDS_REVIEW,
    STATUS_NOT_STARTED,
    STATUS_PROVISIONAL,
    T_E,
    MasteryEvidence,
    NodeMasteryProjection,
    utc_now,
)

# Layers that require confidence ≥ T_e when confidence is present.
_CONFIDENCE_GATED_LAYERS = frozenset({LAYER_CAN_EXPLAIN, LAYER_CAN_TRANSFER})

_NEGATIVE_REASON_CODES = frozenset(
    {
        SCORE_FAIL,
        SCORE_PARTIAL,
        SCORE_NOT_ASSESSED,
        REASON_RULE_CONFLICT,
        REASON_TRANSFER_EVIDENCE_MISSING,
        REASON_LOW_CONFIDENCE,
        REASON_EVIDENCE_MISSING,
    }
)


def _is_low_confidence(evidence: MasteryEvidence, *, t_e: float = T_E) -> bool:
    if evidence.layer not in _CONFIDENCE_GATED_LAYERS:
        return False
    conf = evidence.confidence
    if conf is None:
        return True
    if conf != conf or conf < 0.0 or conf > 1.0:  # NaN / OOB
        return True
    return conf < t_e


def _has_rule_conflict(evidence: MasteryEvidence) -> bool:
    return REASON_RULE_CONFLICT in evidence.reason_codes or any(
        "CONFLICT" in code for code in evidence.reason_codes
    )


def _has_negative_reason(evidence: MasteryEvidence) -> bool:
    return bool(_NEGATIVE_REASON_CODES.intersection(evidence.reason_codes))


def _has_independent_transfer_evidence(evidence: MasteryEvidence) -> bool:
    """Transfer layer must carry independent transfer/scenario/migrate refs."""
    if evidence.layer != LAYER_CAN_TRANSFER:
        return True
    if REASON_TRANSFER_EVIDENCE_MISSING in evidence.reason_codes:
        return False
    for ref in evidence.refs:
        lowered = ref.lower()
        if any(lowered.startswith(prefix) for prefix in TRANSFER_EVIDENCE_PREFIXES):
            return True
    return False


def is_stale_version(evidence: MasteryEvidence) -> bool:
    """D_stale_version=0 → void when course_version ≠ locked_course_version."""
    if evidence.course_version is None or evidence.locked_course_version is None:
        return False
    return evidence.course_version != evidence.locked_course_version


def evidence_eligible_for_positive_projection(
    evidence: MasteryEvidence,
    *,
    t_e: float = T_E,
) -> bool:
    """Quality gate for layer pass. Stale version is checked separately."""
    if evidence.layer not in ASSESSMENT_LAYERS:
        return False
    if is_stale_version(evidence):
        return False
    if _is_low_confidence(evidence, t_e=t_e):
        return False
    if _has_rule_conflict(evidence):
        return False
    if _has_negative_reason(evidence):
        return False
    if not _has_independent_transfer_evidence(evidence):
        return False
    return True


def compute_derate_product(
    evidence: MasteryEvidence,
    *,
    prior_eligible_same_item: bool,
) -> float:
    """Return Σ-factor product for W_eff. Stale → 0 (void)."""
    if is_stale_version(evidence):
        return D_STALE_VERSION
    product = 1.0
    if prior_eligible_same_item and evidence.item_id:
        product *= D_REPEAT
    if evidence.help_pending_retest:
        product *= D_HINT
    return product


def _prior_eligible_same_item(
    evidence: MasteryEvidence,
    ordered: Sequence[MasteryEvidence],
    *,
    t_e: float,
) -> bool:
    """True if an earlier (by id) qualifying row shares the same item_id."""
    if not evidence.item_id:
        return False
    for row in ordered:
        if row.id >= evidence.id:
            break
        if row.item_id != evidence.item_id:
            continue
        if row.user_id != evidence.user_id or row.node_id != evidence.node_id:
            continue
        if evidence_eligible_for_positive_projection(row, t_e=t_e):
            return True
    return False


def effective_layer_weight(
    evidence: MasteryEvidence,
    *,
    prior_eligible_same_item: bool,
    layer_weights: Mapping[str, float],
) -> float:
    base = float(layer_weights.get(evidence.layer, 0.0))
    return base * compute_derate_product(
        evidence, prior_eligible_same_item=prior_eligible_same_item
    )


def select_layer_evidence(
    evidence_rows: Sequence[MasteryEvidence],
    *,
    t_e: float = T_E,
) -> dict[str, MasteryEvidence]:
    """Pick one eligible evidence per layer (deterministic: lowest id wins).

    Layer pass is boolean presence of a qualifying (non-stale) row — never
    built by summing derated weights across multiple weak rows.
    """
    by_layer: dict[str, list[MasteryEvidence]] = {
        layer: [] for layer in ASSESSMENT_LAYERS
    }
    for row in evidence_rows:
        if row.layer not in by_layer:
            continue
        if not evidence_eligible_for_positive_projection(row, t_e=t_e):
            continue
        by_layer[row.layer].append(row)

    selected: dict[str, MasteryEvidence] = {}
    for layer in ASSESSMENT_LAYERS:
        rows = sorted(by_layer[layer], key=lambda e: e.id)
        if rows:
            selected[layer] = rows[0]
    return selected


def compute_display(
    *,
    layers_met: Sequence[str],
    has_any_evidence: bool,
    has_ineligible_only: bool,
    allow_authoritative: bool,
) -> tuple[str, str, bool]:
    """Map internal status → 北辰 §5 display. Returns (status, display, mastered)."""
    if not has_any_evidence and not has_ineligible_only:
        return STATUS_NOT_STARTED, DISPLAY_NOT_STARTED, False
    if has_ineligible_only and not layers_met:
        return STATUS_NEEDS_REVIEW, DISPLAY_NEEDS_REVIEW, False
    if len(layers_met) == 0:
        return STATUS_IN_PROGRESS, DISPLAY_IN_PROGRESS, False
    if len(layers_met) < len(ASSESSMENT_LAYERS):
        return STATUS_PROVISIONAL, DISPLAY_PROVISIONAL, False
    # Three layers AND — authoritative only when algorithm is frozen + version match.
    if allow_authoritative:
        return STATUS_MASTERED, DISPLAY_MASTERED, True
    return STATUS_PROVISIONAL, DISPLAY_PROVISIONAL, False


def project_from_evidence(
    *,
    user_id: str,
    node_id: str,
    evidence_rows: Sequence[MasteryEvidence],
    version: int = 1,
    algorithm_version: str = ALGORITHM_VERSION,
    layer_weights: Mapping[str, float] | None = None,
    t_e: float = T_E,
) -> NodeMasteryProjection:
    """Deterministic projection: same evidence set → same result.

    Authority ``mastered`` only when ``algorithm_version`` matches the frozen
    table **and** all three layers have a qualifying non-stale evidence.
    ``score`` is Σ W_eff for selected layers (display only).
    """
    weights = dict(layer_weights) if layer_weights is not None else dict(LAYER_WEIGHTS)
    allow_authoritative = algorithm_version == ALGORITHM_VERSION

    scoped = [
        e
        for e in evidence_rows
        if e.user_id == user_id
        and e.node_id == node_id
        and e.algorithm_version == algorithm_version
    ]
    scoped_sorted = sorted(scoped, key=lambda e: e.id)

    selected = select_layer_evidence(scoped_sorted, t_e=t_e)
    layers_met = tuple(layer for layer in ASSESSMENT_LAYERS if layer in selected)
    dimensions = {layer: (layer in selected) for layer in ASSESSMENT_LAYERS}

    layer_weights_eff: dict[str, float] = {}
    score = 0.0
    for layer, ev in selected.items():
        prior = _prior_eligible_same_item(ev, scoped_sorted, t_e=t_e)
        w_eff = effective_layer_weight(
            ev,
            prior_eligible_same_item=prior,
            layer_weights=weights,
        )
        layer_weights_eff[layer] = w_eff
        score += w_eff

    eligible_ids = {e.id for e in selected.values()}
    ineligible = [
        e
        for e in scoped_sorted
        if e.id not in eligible_ids and e.layer in ASSESSMENT_LAYERS
    ]
    has_ineligible_only = bool(ineligible) and not layers_met
    status, display, mastered = compute_display(
        layers_met=layers_met,
        has_any_evidence=bool(scoped_sorted),
        has_ineligible_only=has_ineligible_only,
        allow_authoritative=allow_authoritative,
    )

    return NodeMasteryProjection(
        user_id=user_id,
        node_id=node_id,
        dimensions=dimensions,
        score=float(score),
        algorithm_version=algorithm_version,
        algorithm_state=ALGORITHM_STATE if allow_authoritative else "provisional",
        version=version,
        status=status,
        display_status=display,
        mastered=mastered,
        skip_allowed=False,
        layers_met=layers_met,
        evidence_ids=tuple(e.id for e in scoped_sorted),
        layer_weights_eff=layer_weights_eff,
        updated_at=utc_now(),
    )


def project_fingerprint(projection: NodeMasteryProjection) -> tuple[object, ...]:
    """Comparable fingerprint for replay equality (ignore updated_at / version)."""
    return (
        projection.user_id,
        projection.node_id,
        tuple(sorted(projection.dimensions.items())),
        projection.score,
        projection.algorithm_version,
        projection.algorithm_state,
        projection.status,
        projection.display_status,
        projection.mastered,
        projection.skip_allowed,
        projection.layers_met,
        projection.evidence_ids,
        tuple(sorted(projection.layer_weights_eff.items())),
    )


def assert_no_forbidden_copy(text: str) -> None:
    from app.domain.mastery.models import FORBIDDEN_COPY_PHRASES

    for phrase in FORBIDDEN_COPY_PHRASES:
        if phrase in text:
            raise AssertionError(f"forbidden mastery copy found: {phrase!r}")


def layers_incomplete(layers_met: Iterable[str]) -> bool:
    return set(layers_met) != {LAYER_CAN_DO, LAYER_CAN_EXPLAIN, LAYER_CAN_TRANSFER}
