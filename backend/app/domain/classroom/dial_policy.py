"""Deterministic Dial / help / same-level Policy (01 §7A / 灵枢 T4.2).

Counters and intensity live in Graph State / Thread projection — never only in Prompt.
Model proposals are suggestions; this module is the sole authority for intensity/dial
hard rules. Mastery is never updated here.
"""

from __future__ import annotations

from dataclasses import dataclass, field, replace
from typing import Any

POLICY_VERSION = "dial_policy_v0"
POLICY_REF = f"{POLICY_VERSION}.1.0"

INTENSITY_TO_DIAL: dict[str, float] = {
    "explain": 0.0,
    "hint": 0.5,
    "challenge": 1.0,
}
DIAL_TO_INTENSITY: dict[float, str] = {v: k for k, v in INTENSITY_TO_DIAL.items()}
VALID_INTENSITIES: frozenset[str] = frozenset(INTENSITY_TO_DIAL)
VALID_SCRIPT_LEVELS: frozenset[str] = frozenset({"L0", "L1", "L2", "L3", "L4"})
INTENSITY_RANK: dict[str, int] = {"explain": 0, "hint": 1, "challenge": 2}

SAME_LEVEL_FAIL_LIMIT = 2
EXPLAIN_ACTIONS: frozenset[str] = frozenset(
    {"explain", "give_explanation", "remediate_explain"}
)

# Half-implemented this iteration: DIAL-UP / DIAL-DOWN need richer evidence rules.
DIAL_UP_DOWN_STATUS = "half_implemented"


@dataclass(frozen=True)
class DialSnapshot:
    """Authoritative Dial fields for Policy (Thread / Graph State projection)."""

    intensity: str = "hint"
    dial: float = 0.5
    script_level: str = "L0"
    same_level_attempt_count: int = 0
    help_pending_retest: bool = False

    def to_dict(self) -> dict[str, Any]:
        return {
            "intensity": self.intensity,
            "dial": self.dial,
            "script_level": self.script_level,
            "same_level_attempt_count": self.same_level_attempt_count,
            "help_pending_retest": self.help_pending_retest,
        }

    @classmethod
    def from_mapping(cls, data: dict[str, Any] | None) -> DialSnapshot:
        raw = data or {}
        intensity = str(raw.get("intensity") or "hint")
        if intensity not in VALID_INTENSITIES:
            intensity = "hint"
        dial_raw = raw.get("dial")
        if isinstance(dial_raw, int | float):
            dial = float(dial_raw)
        elif intensity in INTENSITY_TO_DIAL:
            dial = INTENSITY_TO_DIAL[intensity]
        else:
            dial = 0.5
        script_level = str(raw.get("script_level") or "L0")
        if script_level not in VALID_SCRIPT_LEVELS:
            script_level = "L0"
        return cls(
            intensity=intensity,
            dial=dial,
            script_level=script_level,
            same_level_attempt_count=max(
                0, int(raw.get("same_level_attempt_count") or 0)
            ),
            help_pending_retest=bool(raw.get("help_pending_retest") or False),
        )


@dataclass(frozen=True)
class ProposedDecision:
    """Model-suggested teaching_decision fields (untrusted)."""

    action: str
    intensity: str
    dial: float
    script_level: str
    proposed_transition: str | None = None
    reason_codes: tuple[str, ...] = ()
    assessment_needed: bool = False
    decision_id: str | None = None

    @classmethod
    def from_mapping(cls, data: dict[str, Any]) -> ProposedDecision:
        reasons = data.get("reason_codes") or ()
        return cls(
            action=str(data.get("action") or "ask_question"),
            intensity=str(data.get("intensity") or "hint"),
            dial=float(data["dial"]) if data.get("dial") is not None else 0.5,
            script_level=str(data.get("script_level") or "L0"),
            proposed_transition=(
                str(data["proposed_transition"])
                if data.get("proposed_transition") is not None
                else None
            ),
            reason_codes=tuple(str(c) for c in reasons),
            assessment_needed=bool(data.get("assessment_needed")),
            decision_id=(
                str(data["decision_id"]) if data.get("decision_id") is not None else None
            ),
        )


@dataclass(frozen=True)
class ApplyHelpResult:
    snapshot: DialSnapshot
    force_action: str
    reason_codes: tuple[str, ...]
    next_teaching_must_explain: bool = True


@dataclass(frozen=True)
class AttemptOutcome:
    snapshot: DialSnapshot
    force_remediating: bool
    force_intensity: str | None
    proposed_transition: str | None
    reason_codes: tuple[str, ...]


@dataclass(frozen=True)
class GateResult:
    """DIAL-GATE outcome: corrected decision + audit; mastery never updated here."""

    accepted: bool
    decision: ProposedDecision
    snapshot: DialSnapshot
    rejected_fields: tuple[str, ...] = ()
    audit_codes: tuple[str, ...] = ()
    mastery_update_allowed: bool = True
    policy_ref: str = POLICY_REF


@dataclass(frozen=True)
class IntensityChangeResult:
    """DIAL-UP / DIAL-DOWN (half-implemented this iteration)."""

    accepted: bool
    snapshot: DialSnapshot
    reason_codes: tuple[str, ...]
    status: str = DIAL_UP_DOWN_STATUS


def dial_for_intensity(intensity: str) -> float:
    if intensity not in INTENSITY_TO_DIAL:
        raise ValueError(f"unknown intensity: {intensity}")
    return INTENSITY_TO_DIAL[intensity]


def intensity_for_dial(dial: float) -> str | None:
    for value, name in DIAL_TO_INTENSITY.items():
        if abs(float(dial) - value) < 1e-9:
            return name
    return None


def apply_help(snapshot: DialSnapshot) -> ApplyHelpResult:
    """DIAL-HELP: force explain within one turn; dial→0; pending retest."""
    next_state = DialSnapshot(
        intensity="explain",
        dial=0.0,
        script_level="L4",
        same_level_attempt_count=snapshot.same_level_attempt_count,
        help_pending_retest=True,
    )
    return ApplyHelpResult(
        snapshot=next_state,
        force_action="explain",
        reason_codes=("DIAL_HELP",),
        next_teaching_must_explain=True,
    )


def record_attempt_failure(
    snapshot: DialSnapshot,
    *,
    at_script_level: str | None = None,
) -> AttemptOutcome:
    """Increment same-level miss counter; ≥2 → REMEDIATING + explain (DIAL-SAME-L2)."""
    level = at_script_level or snapshot.script_level
    if level not in VALID_SCRIPT_LEVELS:
        level = snapshot.script_level

    if level != snapshot.script_level:
        count = 1
    else:
        count = snapshot.same_level_attempt_count + 1

    force = count >= SAME_LEVEL_FAIL_LIMIT
    next_state = DialSnapshot(
        intensity="explain" if force else snapshot.intensity,
        dial=0.0 if force else snapshot.dial,
        script_level=level,
        same_level_attempt_count=count,
        help_pending_retest=snapshot.help_pending_retest,
    )
    reasons: list[str] = ["ATTEMPT_FAIL"]
    if force:
        reasons.append("DIAL_SAME_L2")
    return AttemptOutcome(
        snapshot=next_state,
        force_remediating=force,
        force_intensity="explain" if force else None,
        proposed_transition="REMEDIATING" if force else None,
        reason_codes=tuple(reasons),
    )


def on_check_result(
    snapshot: DialSnapshot,
    *,
    passed: bool,
    at_script_level: str | None = None,
) -> AttemptOutcome:
    """Apply check outcome to same-level counter / help retest flag."""
    if passed:
        cleared_help = False
        if snapshot.help_pending_retest:
            cleared_help = True
        next_state = DialSnapshot(
            intensity=snapshot.intensity,
            dial=snapshot.dial,
            script_level=at_script_level or snapshot.script_level,
            same_level_attempt_count=0,
            help_pending_retest=False if cleared_help else snapshot.help_pending_retest,
        )
        reasons = ["CHECK_PASS"]
        if cleared_help:
            reasons.append("HELP_RETEST_CLEARED")
        return AttemptOutcome(
            snapshot=next_state,
            force_remediating=False,
            force_intensity=None,
            proposed_transition=None,
            reason_codes=tuple(reasons),
        )
    return record_attempt_failure(snapshot, at_script_level=at_script_level)


def gate_model_decision(
    snapshot: DialSnapshot,
    proposed: ProposedDecision,
    *,
    intensity_up_evidence_ok: bool = False,
) -> GateResult:
    """DIAL-GATE: reject Policy-violating intensity/dial/script_level/action.

    Returns a corrected decision suitable for commit. When rejected, mastery must
    not be updated (``mastery_update_allowed=False``).
    """
    rejected: list[str] = []
    audit: list[str] = []
    reasons = list(proposed.reason_codes)

    action = proposed.action
    intensity = proposed.intensity
    dial = float(proposed.dial)
    script_level = proposed.script_level
    transition = proposed.proposed_transition

    if intensity not in VALID_INTENSITIES:
        rejected.append("intensity")
        audit.append("DIAL_GATE_INVALID_INTENSITY")
        intensity = snapshot.intensity

    expected_dial = INTENSITY_TO_DIAL[intensity]
    if abs(dial - expected_dial) > 1e-9:
        rejected.append("dial")
        audit.append("DIAL_GATE_DIAL_MISMATCH")
        dial = expected_dial

    if script_level not in VALID_SCRIPT_LEVELS:
        rejected.append("script_level")
        audit.append("DIAL_GATE_INVALID_SCRIPT_LEVEL")
        script_level = snapshot.script_level

    # DIAL-HELP: help_pending_retest locks explain path until retest clears.
    if snapshot.help_pending_retest:
        if intensity != "explain" or abs(dial - 0.0) > 1e-9:
            rejected.append("intensity")
            if "dial" not in rejected:
                rejected.append("dial")
            audit.append("DIAL_GATE_HELP")
            intensity = "explain"
            dial = 0.0
        if action not in EXPLAIN_ACTIONS:
            rejected.append("action")
            audit.append("DIAL_GATE_HELP_ACTION")
            action = "explain"
        # Help path commits L4 (or equivalent explain script); reject raise-away.
        if snapshot.script_level == "L4" and script_level != "L4":
            rejected.append("script_level")
            audit.append("DIAL_GATE_HELP_SCRIPT_LEVEL")
            script_level = "L4"
        if "DIAL_HELP" not in reasons:
            reasons.append("DIAL_HELP")

    # DIAL-SAME-L2 already tripped on snapshot → force remediate explain.
    if snapshot.same_level_attempt_count >= SAME_LEVEL_FAIL_LIMIT:
        if intensity != "explain" or abs(dial - 0.0) > 1e-9:
            rejected.append("intensity")
            if "dial" not in rejected:
                rejected.append("dial")
            audit.append("DIAL_GATE_SAME_L2")
            intensity = "explain"
            dial = 0.0
        if action not in EXPLAIN_ACTIONS:
            rejected.append("action")
            action = "explain"
        if transition not in (None, "REMEDIATING"):
            rejected.append("proposed_transition")
            audit.append("DIAL_GATE_SAME_L2_TRANSITION")
        transition = "REMEDIATING"
        if "DIAL_SAME_L2" not in reasons:
            reasons.append("DIAL_SAME_L2")

    # DIAL-UP: raising intensity requires evidence (half-rule; default deny).
    current_rank = INTENSITY_RANK.get(snapshot.intensity, 0)
    proposed_rank = INTENSITY_RANK.get(intensity, 0)
    if proposed_rank > current_rank and not intensity_up_evidence_ok:
        if not snapshot.help_pending_retest:
            rejected.append("intensity")
            audit.append("DIAL_GATE_UP_NO_EVIDENCE")
            intensity = snapshot.intensity
            dial = INTENSITY_TO_DIAL[intensity]
            if "DIAL_UP_DENIED" not in reasons:
                reasons.append("DIAL_UP_DENIED")

    # Deduplicate rejected while preserving order.
    seen: set[str] = set()
    rejected_unique: list[str] = []
    for item in rejected:
        if item not in seen:
            seen.add(item)
            rejected_unique.append(item)

    accepted = len(rejected_unique) == 0
    decision = ProposedDecision(
        action=action,
        intensity=intensity,
        dial=dial,
        script_level=script_level,
        proposed_transition=transition,
        reason_codes=tuple(dict.fromkeys(reasons)),
        assessment_needed=proposed.assessment_needed,
        decision_id=proposed.decision_id,
    )
    return GateResult(
        accepted=accepted,
        decision=decision,
        snapshot=snapshot,
        rejected_fields=tuple(rejected_unique),
        audit_codes=tuple(dict.fromkeys(audit)),
        mastery_update_allowed=accepted,
        policy_ref=POLICY_REF,
    )


def try_intensity_up(
    snapshot: DialSnapshot,
    *,
    target: str,
    evidence_ok: bool,
) -> IntensityChangeResult:
    """DIAL-UP half-implementation: require evidence; otherwise reject."""
    if target not in VALID_INTENSITIES:
        return IntensityChangeResult(
            accepted=False,
            snapshot=snapshot,
            reason_codes=("DIAL_UP_INVALID_TARGET",),
        )
    if INTENSITY_RANK[target] <= INTENSITY_RANK.get(snapshot.intensity, 0):
        return IntensityChangeResult(
            accepted=False,
            snapshot=snapshot,
            reason_codes=("DIAL_UP_NOT_AN_UPGRADE",),
        )
    if not evidence_ok:
        return IntensityChangeResult(
            accepted=False,
            snapshot=snapshot,
            reason_codes=("DIAL_UP_NO_EVIDENCE",),
        )
    if snapshot.help_pending_retest:
        return IntensityChangeResult(
            accepted=False,
            snapshot=snapshot,
            reason_codes=("DIAL_UP_BLOCKED_BY_HELP",),
        )
    next_state = replace(
        snapshot,
        intensity=target,
        dial=INTENSITY_TO_DIAL[target],
    )
    return IntensityChangeResult(
        accepted=True,
        snapshot=next_state,
        reason_codes=("DIAL_UP",),
    )


def try_intensity_down(
    snapshot: DialSnapshot,
    *,
    target: str | None = None,
) -> IntensityChangeResult:
    """DIAL-DOWN half-implementation: one step down, or explicit target ≤ current."""
    current = snapshot.intensity
    if target is None:
        rank = INTENSITY_RANK.get(current, 0)
        if rank <= 0:
            return IntensityChangeResult(
                accepted=False,
                snapshot=snapshot,
                reason_codes=("DIAL_DOWN_ALREADY_MIN",),
            )
        target = {1: "explain", 2: "hint"}[rank]
    if target not in VALID_INTENSITIES:
        return IntensityChangeResult(
            accepted=False,
            snapshot=snapshot,
            reason_codes=("DIAL_DOWN_INVALID_TARGET",),
        )
    if INTENSITY_RANK[target] >= INTENSITY_RANK.get(current, 0):
        return IntensityChangeResult(
            accepted=False,
            snapshot=snapshot,
            reason_codes=("DIAL_DOWN_NOT_A_DOWNGRADE",),
        )
    next_state = replace(
        snapshot,
        intensity=target,
        dial=INTENSITY_TO_DIAL[target],
    )
    return IntensityChangeResult(
        accepted=True,
        snapshot=next_state,
        reason_codes=("DIAL_DOWN",),
    )


def assert_reply_respects_committed(
    *,
    committed_intensity: str,
    committed_dial: float,
    committed_proposed_transition: str | None,
    reply_structured: dict[str, Any],
) -> None:
    """teaching_reply must not rewrite committed intensity / dial / transition."""
    if reply_structured.get("committed_intensity") not in (
        None,
        committed_intensity,
    ):
        raise RuntimeError("teaching_reply attempted to rewrite intensity")
    reply_dial = reply_structured.get("committed_dial")
    if reply_dial is not None and abs(float(reply_dial) - float(committed_dial)) > 1e-9:
        raise RuntimeError("teaching_reply attempted to rewrite dial")
    if reply_structured.get("committed_proposed_transition") not in (
        None,
        committed_proposed_transition,
    ):
        raise RuntimeError("teaching_reply attempted to rewrite proposed_transition")


@dataclass
class DialAuditEvent:
    """Optional audit payload for learning_event (no mastery)."""

    event_type: str = "dial_policy_applied"
    policy_ref: str = POLICY_REF
    rule_ids: list[str] = field(default_factory=list)
    rejected_fields: list[str] = field(default_factory=list)
    snapshot: dict[str, Any] = field(default_factory=dict)

    def to_payload(self) -> dict[str, Any]:
        return {
            "policy_ref": self.policy_ref,
            "rule_ids": list(self.rule_ids),
            "rejected_fields": list(self.rejected_fields),
            "snapshot": dict(self.snapshot),
        }
