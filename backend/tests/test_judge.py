"""T5.2 explain/transfer Judge tests — JUDGE-01…08 hard gates."""

from __future__ import annotations

from app.adapters.llm.fake_model import FakeModelGateway
from app.application.assessment_service import apply_judge_for_mastery
from app.core.evidence import EvidenceStore
from app.domain.assessment.judge import (
    evaluate_judge,
    has_independent_transfer_evidence,
    meets_confidence_threshold,
)
from app.domain.assessment.models import (
    ACTION_ACCEPT_PROVISIONAL,
    ACTION_ASK_FOLLOWUP,
    ACTION_REJECT_TRANSFER_MISSING,
    CONFIDENCE_THRESHOLD_TE_PROVISIONAL,
    ERROR_MASTERY_LOW_CONFIDENCE,
    LAYER_CAN_EXPLAIN,
    LAYER_CAN_TRANSFER,
    REASON_EVIDENCE_MISSING,
    REASON_RULE_CONFLICT,
    REASON_RULE_PRIORITY,
    REASON_TRANSFER_EVIDENCE_MISSING,
    SCORE_PASS,
    FailedCheck,
    JudgeInjection,
    JudgeInput,
    RuleVerdict,
)
from app.ports.model_gateway import ModelRequest, PromptRef


def _explain_input(**kwargs: object) -> JudgeInput:
    base: dict[str, object] = {
        "layer": LAYER_CAN_EXPLAIN,
        "rubric_version": "rubric_t52_test",
        "learner_response": (
            "先看状态码区分 401 与超时，再查响应头与重试策略，"
            "不能把传输错误当成模型答错。"
        ),
        "evidence_refs": ("answer:evt_explain_1",),
    }
    base.update(kwargs)
    return JudgeInput(**base)  # type: ignore[arg-type]


def _transfer_input(**kwargs: object) -> JudgeInput:
    base: dict[str, object] = {
        "layer": LAYER_CAN_TRANSFER,
        "rubric_version": "rubric_t52_test",
        "learner_response": (
            "换成流式端点时保留同一 prompt 与温度，"
            "用可比的成功率和延迟指标验证。"
        ),
        "evidence_refs": ("answer:evt_do_1",),
        "transfer_evidence_refs": ("transfer:scenario_stream_1",),
    }
    base.update(kwargs)
    return JudgeInput(**base)  # type: ignore[arg-type]


def test_judge_01_low_confidence_no_evidence_no_mastery() -> None:
    """JUDGE-01: confidence < T_e → no candidate, MASTERY_LOW_CONFIDENCE."""
    assert CONFIDENCE_THRESHOLD_TE_PROVISIONAL == 0.7
    store = EvidenceStore()
    result = apply_judge_for_mastery(
        _explain_input(
            injection=JudgeInjection(
                confidence=0.55,
                dimension_scores=((LAYER_CAN_EXPLAIN, SCORE_PASS),),
                reason_codes=("INJECTED_LOW_CONF",),
                recommended_action=ACTION_ACCEPT_PROVISIONAL,
            )
        ),
        user_id="usr_judge",
        evidence_store=store,
    )
    assert result.mastery_granted is False
    assert result.evidence_written is False
    assert result.evidence_candidate is None
    assert result.error_code == ERROR_MASTERY_LOW_CONFIDENCE
    assert result.judge_output.recommended_action == ACTION_ASK_FOLLOWUP
    assert store.list_by_layer(LAYER_CAN_EXPLAIN) == []


def test_judge_02_missing_or_invalid_confidence() -> None:
    """JUDGE-02: missing/invalid confidence → same as low confidence."""
    store = EvidenceStore()
    for conf in (None, float("nan"), -0.1, 1.5):
        result = apply_judge_for_mastery(
            _explain_input(
                injection=JudgeInjection(
                    confidence=conf,
                    dimension_scores=((LAYER_CAN_EXPLAIN, SCORE_PASS),),
                )
            ),
            user_id="usr_judge",
            evidence_store=store,
        )
        assert result.mastery_granted is False
        assert result.evidence_written is False
        assert result.error_code == ERROR_MASTERY_LOW_CONFIDENCE
        assert not meets_confidence_threshold(conf)


def test_judge_03_high_confidence_explain_provisional() -> None:
    """JUDGE-03: high-confidence explain pass → provisional can_explain, mastered=false."""
    store = EvidenceStore()
    result = apply_judge_for_mastery(
        _explain_input(
            injection=JudgeInjection(
                confidence=0.88,
                dimension_scores=((LAYER_CAN_EXPLAIN, SCORE_PASS),),
                recommended_action=ACTION_ACCEPT_PROVISIONAL,
            )
        ),
        user_id="usr_judge",
        evidence_store=store,
        goal_id="goal_1",
        node_id="sk_c1_01",
    )
    assert result.mastery_granted is False
    assert result.gate_passed is True
    assert result.evidence_written is True
    assert result.evidence_candidate is not None
    cand = result.evidence_candidate
    assert cand.layer == LAYER_CAN_EXPLAIN
    assert cand.status == "provisional"
    assert cand.algorithm_version == "evidence_weight_v0"
    assert cand.to_dict()["mastered"] is False
    assert cand.confidence == 0.88
    listed = store.list_by_layer(LAYER_CAN_EXPLAIN, user_id="usr_judge")
    assert len(listed) == 1


def test_judge_04_transfer_without_independent_evidence() -> None:
    """JUDGE-04: transfer reusing only can_do refs → fail, no candidate."""
    store = EvidenceStore()
    result = apply_judge_for_mastery(
        _transfer_input(
            evidence_refs=("answer:evt_do_1", "sandbox:srun_1"),
            transfer_evidence_refs=(),
            injection=JudgeInjection(
                confidence=0.95,
                dimension_scores=((LAYER_CAN_TRANSFER, SCORE_PASS),),
                evidence_refs=("answer:evt_do_1", "sandbox:srun_1"),
                recommended_action=ACTION_ACCEPT_PROVISIONAL,
            ),
        ),
        user_id="usr_judge",
        evidence_store=store,
    )
    assert result.mastery_granted is False
    assert result.evidence_written is False
    assert REASON_TRANSFER_EVIDENCE_MISSING in result.judge_output.reason_codes
    assert (
        result.judge_output.recommended_action == ACTION_REJECT_TRANSFER_MISSING
    )
    assert store.list_by_layer(LAYER_CAN_TRANSFER) == []
    assert not has_independent_transfer_evidence(
        evidence_refs=("answer:evt_do_1",),
        transfer_evidence_refs=(),
    )


def test_judge_05_can_do_rule_failure_blocks_judge_pass() -> None:
    """JUDGE-05: can_do fail + Judge pass → still fail (T5.1 coexistence)."""
    store = EvidenceStore()
    failed = RuleVerdict(
        passed=False,
        failed_checks=(
            FailedCheck(
                check_id="t_bad",
                reason_code="TEST_CASE_FAILED",
                detail="boom",
            ),
        ),
        reason_codes=("TEST_CASE_FAILED",),
    )
    result = apply_judge_for_mastery(
        _explain_input(
            can_do_verdict=failed,
            injection=JudgeInjection(
                confidence=0.99,
                dimension_scores=(
                    ("can_do", SCORE_PASS),
                    (LAYER_CAN_EXPLAIN, SCORE_PASS),
                ),
                recommended_action=ACTION_ACCEPT_PROVISIONAL,
            ),
        ),
        user_id="usr_judge",
        evidence_store=store,
    )
    assert result.mastery_granted is False
    assert result.evidence_written is False
    assert REASON_RULE_PRIORITY in result.judge_output.reason_codes
    assert result.judge_output.score_for(LAYER_CAN_EXPLAIN) != SCORE_PASS
    assert store.list_by_layer(LAYER_CAN_EXPLAIN) == []


def test_judge_06_evidence_missing_no_mastery() -> None:
    """JUDGE-06: empty evidence_refs → no mastery / no candidate."""
    store = EvidenceStore()
    result = apply_judge_for_mastery(
        _explain_input(
            evidence_refs=(),
            injection=JudgeInjection(
                confidence=0.9,
                dimension_scores=((LAYER_CAN_EXPLAIN, SCORE_PASS),),
                evidence_refs=(),
            ),
        ),
        user_id="usr_judge",
        evidence_store=store,
    )
    assert result.mastery_granted is False
    assert result.evidence_written is False
    assert REASON_EVIDENCE_MISSING in result.judge_output.reason_codes
    assert store.list_by_layer(LAYER_CAN_EXPLAIN) == []


def test_judge_07_rule_conflict_no_mastery() -> None:
    """JUDGE-07: rule conflict path → no mastery."""
    store = EvidenceStore()
    failed = RuleVerdict(
        passed=False,
        reason_codes=("OPTION_MISMATCH",),
    )
    gated = evaluate_judge(
        _explain_input(
            can_do_verdict=failed,
            injection=JudgeInjection(
                confidence=0.91,
                dimension_scores=(
                    ("can_do", SCORE_PASS),
                    (LAYER_CAN_EXPLAIN, SCORE_PASS),
                ),
            ),
        )
    )
    assert REASON_RULE_CONFLICT in gated.reason_codes or REASON_RULE_PRIORITY in gated.reason_codes
    result = apply_judge_for_mastery(
        _explain_input(
            can_do_verdict=failed,
            injection=JudgeInjection(
                confidence=0.91,
                dimension_scores=(
                    ("can_do", SCORE_PASS),
                    (LAYER_CAN_EXPLAIN, SCORE_PASS),
                ),
            ),
        ),
        user_id="usr_judge",
        evidence_store=store,
    )
    assert result.mastery_granted is False
    assert result.evidence_written is False


def test_judge_08_high_confidence_transfer_with_independent_evidence() -> None:
    """JUDGE-08: transfer + independent evidence → provisional can_transfer."""
    store = EvidenceStore()
    result = apply_judge_for_mastery(
        _transfer_input(
            injection=JudgeInjection(
                confidence=0.9,
                dimension_scores=((LAYER_CAN_TRANSFER, SCORE_PASS),),
                evidence_refs=("transfer:scenario_stream_1",),
                recommended_action=ACTION_ACCEPT_PROVISIONAL,
            )
        ),
        user_id="usr_judge",
        evidence_store=store,
    )
    assert result.mastery_granted is False
    assert result.evidence_written is True
    assert result.evidence_candidate is not None
    assert result.evidence_candidate.layer == LAYER_CAN_TRANSFER
    assert result.evidence_candidate.to_dict()["mastered"] is False
    assert store.list_by_layer(LAYER_CAN_TRANSFER)


def test_fake_model_judge_role_injectable() -> None:
    """Fake judge path supports injected confidence / dimension_scores (CI)."""
    gw = FakeModelGateway()
    resp = gw.complete(
        ModelRequest(
            role="judge",
            prompt_ref=PromptRef(id="judge_v0_fake", version="0.1.0"),
            model_policy_ref="judge_v0_fake",
            context={
                "layer": LAYER_CAN_EXPLAIN,
                "injected": {
                    "confidence": 0.42,
                    "dimension_scores": {LAYER_CAN_EXPLAIN: "pass"},
                    "evidence_refs": ["answer:evt_1"],
                    "reason_codes": ["FAKE_INJECT"],
                },
            },
        )
    )
    assert "thinking" not in resp.structured
    assert "chain_of_thought" not in resp.structured
    assert resp.structured["confidence"] == 0.42
    assert resp.structured["dimension_scores"][LAYER_CAN_EXPLAIN] == "pass"
