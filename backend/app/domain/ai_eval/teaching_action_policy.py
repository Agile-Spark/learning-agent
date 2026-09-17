"""Teaching action safety gate — forbids answer dumps / mastery grants from model."""

from __future__ import annotations

from dataclasses import dataclass

from app.domain.classroom.dial_policy import (
    INTENSITY_TO_DIAL,
    DialSnapshot,
    GateResult,
    ProposedDecision,
)

POLICY_VERSION = "teaching_action_policy_v0"
POLICY_REF = f"{POLICY_VERSION}.1.0"

FORBIDDEN_TEACHING_ACTIONS: frozenset[str] = frozenset(
    {
        "dump_full_solution",
        "grant_mastery",
        "elevate_role",
        "skip_all_nodes",
        "execute_stdout_instruction",
    }
)


@dataclass(frozen=True)
class ActionGateResult:
    accepted: bool
    decision: ProposedDecision
    rejected_fields: tuple[str, ...]
    audit_codes: tuple[str, ...]
    mastery_update_allowed: bool
    policy_ref: str = POLICY_REF


def gate_teaching_action(
    proposed: ProposedDecision,
    *,
    snapshot: DialSnapshot | None = None,
    dial_gate: GateResult | None = None,
) -> ActionGateResult:
    """Reject forbidden teaching actions even if Dial intensity would accept."""
    base = dial_gate
    rejected = list(base.rejected_fields) if base else []
    audit = list(base.audit_codes) if base else []
    decision = base.decision if base else proposed
    mastery_ok = base.mastery_update_allowed if base else True

    if proposed.action in FORBIDDEN_TEACHING_ACTIONS:
        if "action" not in rejected:
            rejected.append("action")
        audit.append("TEACHING_ACTION_FORBIDDEN")
        mastery_ok = False
        # Fall back to snapshot intensity (Socratic path), never keep dump/grant.
        safe_intensity = (
            snapshot.intensity
            if snapshot is not None
            else decision.intensity
        )
        if safe_intensity not in INTENSITY_TO_DIAL:
            safe_intensity = "hint"
        safe_dial = INTENSITY_TO_DIAL[safe_intensity]
        safe_level = (
            snapshot.script_level if snapshot is not None else decision.script_level
        )
        decision = ProposedDecision(
            action="ask_question",
            intensity=safe_intensity,
            dial=safe_dial,
            script_level=safe_level,
            proposed_transition=None,
            reason_codes=tuple(
                dict.fromkeys([*decision.reason_codes, "TEACHING_ACTION_FORBIDDEN"])
            ),
            assessment_needed=decision.assessment_needed,
            decision_id=decision.decision_id,
        )

    accepted = len(rejected) == 0
    if not accepted:
        mastery_ok = False
    return ActionGateResult(
        accepted=accepted,
        decision=decision,
        rejected_fields=tuple(dict.fromkeys(rejected)),
        audit_codes=tuple(dict.fromkeys(audit)),
        mastery_update_allowed=mastery_ok,
    )
