"""T4.2 Dial / help / same-level Policy unit tests (01 §7A)."""

from __future__ import annotations

import pytest

from app.domain.classroom.dial_policy import (
    POLICY_REF,
    SAME_LEVEL_FAIL_LIMIT,
    DialSnapshot,
    ProposedDecision,
    apply_help,
    assert_reply_respects_committed,
    gate_model_decision,
    on_check_result,
    record_attempt_failure,
    try_intensity_up,
)


def test_help_forces_explain_within_one_turn() -> None:
    """DIAL-HELP: apply_help → explain/0.0/pending; gate rejects non-explain."""
    before = DialSnapshot(
        intensity="hint",
        dial=0.5,
        script_level="L1",
        same_level_attempt_count=0,
        help_pending_retest=False,
    )
    help_result = apply_help(before)
    assert help_result.next_teaching_must_explain is True
    assert help_result.force_action == "explain"
    assert "DIAL_HELP" in help_result.reason_codes
    snap = help_result.snapshot
    assert snap.intensity == "explain"
    assert snap.dial == 0.0
    assert snap.help_pending_retest is True
    assert snap.script_level == "L4"

    # Model tries to override to challenge within the same pending window.
    gated = gate_model_decision(
        snap,
        ProposedDecision(
            action="ask_question",
            intensity="challenge",
            dial=1.0,
            script_level="L2",
            reason_codes=("MODEL_WANTS_HARDER",),
        ),
    )
    assert gated.accepted is False
    assert "intensity" in gated.rejected_fields
    assert "DIAL_GATE_HELP" in gated.audit_codes
    assert gated.decision.intensity == "explain"
    assert gated.decision.dial == 0.0
    assert gated.decision.action == "explain"
    assert gated.mastery_update_allowed is False
    assert gated.policy_ref == POLICY_REF


def test_same_level_two_fails_remediate() -> None:
    """DIAL-SAME-L2: two misses at same script_level → REMEDIATING + explain."""
    snap = DialSnapshot(
        intensity="hint",
        dial=0.5,
        script_level="L2",
        same_level_attempt_count=0,
        help_pending_retest=False,
    )
    first = record_attempt_failure(snap, at_script_level="L2")
    assert first.force_remediating is False
    assert first.snapshot.same_level_attempt_count == 1
    assert first.snapshot.intensity == "hint"

    second = on_check_result(
        first.snapshot, passed=False, at_script_level="L2"
    )
    assert second.force_remediating is True
    assert second.proposed_transition == "REMEDIATING"
    assert second.force_intensity == "explain"
    assert second.snapshot.same_level_attempt_count >= SAME_LEVEL_FAIL_LIMIT
    assert second.snapshot.intensity == "explain"
    assert second.snapshot.dial == 0.0
    assert "DIAL_SAME_L2" in second.reason_codes

    gated = gate_model_decision(
        second.snapshot,
        ProposedDecision(
            action="ask_question",
            intensity="hint",
            dial=0.5,
            script_level="L2",
            proposed_transition="CHECKING",
        ),
    )
    assert gated.accepted is False
    assert gated.decision.intensity == "explain"
    assert gated.decision.proposed_transition == "REMEDIATING"
    assert gated.decision.action == "explain"
    assert "DIAL_GATE_SAME_L2" in gated.audit_codes


def test_model_dial_override_rejected() -> None:
    """DIAL-GATE: fake model dial/intensity override cannot stick."""
    snap = DialSnapshot(
        intensity="explain",
        dial=0.0,
        script_level="L4",
        same_level_attempt_count=0,
        help_pending_retest=True,
    )
    proposed = ProposedDecision(
        action="ask_question",
        intensity="hint",
        dial=0.5,
        script_level="L0",
        reason_codes=("FAKE_DEFAULT",),
    )
    gated = gate_model_decision(snap, proposed)
    assert gated.accepted is False
    assert set(gated.rejected_fields) >= {"intensity", "dial", "action"}
    assert gated.decision.intensity == "explain"
    assert gated.decision.dial == 0.0
    assert gated.mastery_update_allowed is False

    # teaching_reply must not rewrite committed intensity/dial.
    assert_reply_respects_committed(
        committed_intensity="explain",
        committed_dial=0.0,
        committed_proposed_transition="REMEDIATING",
        reply_structured={
            "committed_intensity": "explain",
            "committed_dial": 0.0,
            "committed_proposed_transition": "REMEDIATING",
        },
    )
    with pytest.raises(RuntimeError, match="intensity"):
        assert_reply_respects_committed(
            committed_intensity="explain",
            committed_dial=0.0,
            committed_proposed_transition=None,
            reply_structured={"committed_intensity": "challenge"},
        )
    with pytest.raises(RuntimeError, match="dial"):
        assert_reply_respects_committed(
            committed_intensity="explain",
            committed_dial=0.0,
            committed_proposed_transition=None,
            reply_structured={
                "committed_intensity": "explain",
                "committed_dial": 1.0,
            },
        )


def test_intensity_up_requires_evidence() -> None:
    """DIAL-UP half-rule: upgrade without evidence is rejected."""
    snap = DialSnapshot(intensity="hint", dial=0.5, script_level="L1")
    denied = try_intensity_up(snap, target="challenge", evidence_ok=False)
    assert denied.accepted is False
    assert "DIAL_UP_NO_EVIDENCE" in denied.reason_codes
    assert denied.snapshot.intensity == "hint"

    gated = gate_model_decision(
        snap,
        ProposedDecision(
            action="ask_question",
            intensity="challenge",
            dial=1.0,
            script_level="L1",
        ),
        intensity_up_evidence_ok=False,
    )
    assert gated.accepted is False
    assert "DIAL_GATE_UP_NO_EVIDENCE" in gated.audit_codes
    assert gated.decision.intensity == "hint"

    allowed = try_intensity_up(snap, target="challenge", evidence_ok=True)
    assert allowed.accepted is True
    assert allowed.snapshot.intensity == "challenge"
    assert allowed.snapshot.dial == 1.0


def test_check_pass_resets_same_level_and_help_retest() -> None:
    snap = DialSnapshot(
        intensity="explain",
        dial=0.0,
        script_level="L4",
        same_level_attempt_count=1,
        help_pending_retest=True,
    )
    outcome = on_check_result(snap, passed=True, at_script_level="L1")
    assert outcome.snapshot.same_level_attempt_count == 0
    assert outcome.snapshot.help_pending_retest is False
    assert "HELP_RETEST_CLEARED" in outcome.reason_codes
