"""Assessment models — can_do rules (T5.1) + explain/transfer Judge (T5.2).

RuleVerdict is frozen and has no model-overridable pass field — callers must
use ``cannot_override_with_model`` before trusting any Judge/Fake suggestion.

Judge confidence threshold ``T_e`` is provisional until 北辰/教研/明镜 sign-off.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import UTC, datetime
from typing import Any

LAYER_CAN_DO = "can_do"
LAYER_CAN_EXPLAIN = "can_explain"
LAYER_CAN_TRANSFER = "can_transfer"
ASSESSMENT_LAYERS = frozenset({LAYER_CAN_DO, LAYER_CAN_EXPLAIN, LAYER_CAN_TRANSFER})

ALGORITHM_VERSION_PROVISIONAL = "evidence_weight_v0"
EVIDENCE_STATUS_PROVISIONAL = "provisional"

# Provisional low-confidence threshold (01 §7.3). NOT frozen — pending sign-off.
CONFIDENCE_THRESHOLD_TE_PROVISIONAL: float = 0.7

ERROR_MASTERY_LOW_CONFIDENCE = "MASTERY_LOW_CONFIDENCE"

REASON_RULE_PRIORITY = "RULE_PRIORITY_CAN_DO"
REASON_EXPECTED_OUTPUT_MISMATCH = "EXPECTED_OUTPUT_MISMATCH"
REASON_OPTION_MISMATCH = "OPTION_MISMATCH"
REASON_TEST_CASE_FAILED = "TEST_CASE_FAILED"
REASON_NO_CHECKS = "NO_CHECKS_PROVIDED"
REASON_CAN_DO_PASS = "CAN_DO_RULE_PASS"
REASON_EVIDENCE_MISSING = "EVIDENCE_MISSING"
REASON_RULE_CONFLICT = "RULE_CONFLICT"
REASON_TRANSFER_EVIDENCE_MISSING = "TRANSFER_EVIDENCE_MISSING"
REASON_LOW_CONFIDENCE = "LOW_CONFIDENCE"
REASON_DIMENSION_NOT_PASS = "DIMENSION_NOT_PASS"
REASON_JUDGE_PASS = "JUDGE_LAYER_PASS"

SCORE_PASS = "pass"
SCORE_PARTIAL = "partial"
SCORE_FAIL = "fail"
SCORE_NOT_ASSESSED = "not_assessed"
VALID_DIMENSION_SCORES = frozenset(
    {SCORE_PASS, SCORE_PARTIAL, SCORE_FAIL, SCORE_NOT_ASSESSED}
)

ACTION_ASK_FOLLOWUP = "ask_targeted_followup"
ACTION_ACCEPT_PROVISIONAL = "accept_provisional_evidence"
ACTION_REJECT_NO_MASTERY = "reject_no_mastery"
ACTION_REJECT_TRANSFER_MISSING = "reject_transfer_evidence_missing"

# Independent transfer evidence ref prefixes (01 §7.1 — must not reuse do/explain only).
TRANSFER_EVIDENCE_PREFIXES = ("transfer:", "scenario:", "migrate:")


def utc_now() -> datetime:
    return datetime.now(UTC)


@dataclass(frozen=True, slots=True)
class FailedCheck:
    """One deterministic check that did not pass."""

    check_id: str
    reason_code: str
    detail: str | None = None

    def to_dict(self) -> dict[str, Any]:
        payload: dict[str, Any] = {
            "check_id": self.check_id,
            "reason_code": self.reason_code,
        }
        if self.detail is not None:
            payload["detail"] = self.detail
        return payload


@dataclass(frozen=True, slots=True)
class RuleVerdict:
    """Authoritative can_do result — not writable by model/Judge fields."""

    passed: bool
    failed_checks: tuple[FailedCheck, ...] = ()
    layer: str = LAYER_CAN_DO
    reason_codes: tuple[str, ...] = ()

    def to_dict(self) -> dict[str, Any]:
        return {
            "passed": self.passed,
            "failed_checks": [c.to_dict() for c in self.failed_checks],
            "layer": self.layer,
            "reason_codes": list(self.reason_codes),
        }


@dataclass(frozen=True, slots=True)
class ModelSuggestion:
    """Untrusted model/Judge suggestion (may claim pass incorrectly)."""

    passed: bool | None = None
    dimension_scores: tuple[tuple[str, str], ...] = ()
    confidence: float | None = None
    reason_codes: tuple[str, ...] = ()

    @classmethod
    def from_mapping(cls, data: dict[str, Any] | None) -> ModelSuggestion | None:
        if not data:
            return None
        scores_raw = data.get("dimension_scores") or {}
        scores: tuple[tuple[str, str], ...] = ()
        if isinstance(scores_raw, dict):
            scores = tuple((str(k), str(v)) for k, v in scores_raw.items())
        passed = data.get("passed")
        conf = data.get("confidence")
        return cls(
            passed=bool(passed) if passed is not None else None,
            dimension_scores=scores,
            confidence=float(conf) if conf is not None else None,
            reason_codes=tuple(str(c) for c in (data.get("reason_codes") or [])),
        )


@dataclass(frozen=True, slots=True)
class ExpectedOutputCheck:
    """Exact or normalized string comparison."""

    check_id: str
    expected: str
    actual: str
    normalize: bool = True


@dataclass(frozen=True, slots=True)
class OptionChoiceCheck:
    """Structured multiple-choice by option_id."""

    check_id: str
    selected_option_id: str
    correct_option_id: str


@dataclass(frozen=True, slots=True)
class SandboxTestResult:
    """One mock/sandbox unit-test outcome (T6 isolation not required)."""

    test_id: str
    passed: bool
    message: str | None = None


@dataclass(frozen=True, slots=True)
class RuleEvalInput:
    """Submission payload for the can_do rule engine."""

    expected_outputs: tuple[ExpectedOutputCheck, ...] = ()
    option_choices: tuple[OptionChoiceCheck, ...] = ()
    test_results: tuple[SandboxTestResult, ...] = ()

    def has_any_check(self) -> bool:
        return bool(self.expected_outputs or self.option_choices or self.test_results)

    @classmethod
    def from_mapping(cls, data: dict[str, Any] | None) -> RuleEvalInput | None:
        if not data:
            return None
        expected: list[ExpectedOutputCheck] = []
        for idx, raw in enumerate(data.get("expected_outputs") or []):
            if not isinstance(raw, dict):
                continue
            expected.append(
                ExpectedOutputCheck(
                    check_id=str(raw.get("check_id") or f"expected_{idx}"),
                    expected=str(raw.get("expected") or ""),
                    actual=str(raw.get("actual") or ""),
                    normalize=bool(raw.get("normalize", True)),
                )
            )
        # Single-object shorthand
        single_eo = data.get("expected_output")
        if isinstance(single_eo, dict):
            expected.append(
                ExpectedOutputCheck(
                    check_id=str(single_eo.get("check_id") or "expected_0"),
                    expected=str(single_eo.get("expected") or ""),
                    actual=str(single_eo.get("actual") or ""),
                    normalize=bool(single_eo.get("normalize", True)),
                )
            )

        options: list[OptionChoiceCheck] = []
        for idx, raw in enumerate(data.get("option_choices") or []):
            if not isinstance(raw, dict):
                continue
            options.append(
                OptionChoiceCheck(
                    check_id=str(raw.get("check_id") or f"option_{idx}"),
                    selected_option_id=str(raw.get("selected_option_id") or ""),
                    correct_option_id=str(raw.get("correct_option_id") or ""),
                )
            )
        single_opt = data.get("option_choice")
        if isinstance(single_opt, dict):
            options.append(
                OptionChoiceCheck(
                    check_id=str(single_opt.get("check_id") or "option_0"),
                    selected_option_id=str(single_opt.get("selected_option_id") or ""),
                    correct_option_id=str(single_opt.get("correct_option_id") or ""),
                )
            )

        tests: list[SandboxTestResult] = []
        for raw in data.get("test_results") or []:
            if not isinstance(raw, dict):
                continue
            tests.append(
                SandboxTestResult(
                    test_id=str(raw.get("test_id") or raw.get("id") or "test"),
                    passed=bool(raw.get("passed")),
                    message=(
                        str(raw["message"]) if raw.get("message") is not None else None
                    ),
                )
            )

        result = cls(
            expected_outputs=tuple(expected),
            option_choices=tuple(options),
            test_results=tuple(tests),
        )
        return result if result.has_any_check() else None


@dataclass(frozen=True, slots=True)
class EvidenceCandidate:
    """Provisional layer evidence — not a mastered projection (T5.1/T5.2 → T5.3)."""

    id: str
    layer: str = LAYER_CAN_DO
    status: str = EVIDENCE_STATUS_PROVISIONAL
    algorithm_version: str = ALGORITHM_VERSION_PROVISIONAL
    source_event: str = "practice.sandbox_result_recorded"
    practice_run_id: str | None = None
    practice_id: str | None = None
    thread_id: str | None = None
    goal_id: str | None = None
    node_id: str | None = None
    user_id: str | None = None
    rubric_criterion_id: str = LAYER_CAN_DO
    reason_codes: tuple[str, ...] = ()
    created_at: datetime = field(default_factory=utc_now)
    # T5.2 Judge structured fields (optional for can_do).
    rubric_version: str | None = None
    confidence: float | None = None
    dimension_scores: tuple[tuple[str, str], ...] = ()
    evidence_refs: tuple[str, ...] = ()
    recommended_action: str | None = None

    def to_dict(self) -> dict[str, Any]:
        payload: dict[str, Any] = {
            "id": self.id,
            "layer": self.layer,
            "status": self.status,
            "algorithm_version": self.algorithm_version,
            "source_event": self.source_event,
            "practice_run_id": self.practice_run_id,
            "practice_id": self.practice_id,
            "thread_id": self.thread_id,
            "goal_id": self.goal_id,
            "node_id": self.node_id,
            "user_id": self.user_id,
            "rubric_criterion_id": self.rubric_criterion_id,
            "reason_codes": list(self.reason_codes),
            "created_at": self.created_at.isoformat(),
            # Explicit: T5.1/T5.2 must not claim mastery.
            "mastered": False,
        }
        if self.rubric_version is not None:
            payload["rubric_version"] = self.rubric_version
        if self.confidence is not None:
            payload["confidence"] = self.confidence
        if self.dimension_scores:
            payload["dimension_scores"] = dict(self.dimension_scores)
        if self.evidence_refs:
            payload["evidence_refs"] = list(self.evidence_refs)
        if self.recommended_action is not None:
            payload["recommended_action"] = self.recommended_action
        return payload


@dataclass(frozen=True, slots=True)
class JudgeInjection:
    """CI / Fake: inject structured Judge fields without calling a live model."""

    confidence: float | None = None
    dimension_scores: tuple[tuple[str, str], ...] = ()
    reason_codes: tuple[str, ...] = ()
    recommended_action: str | None = None
    evidence_refs: tuple[str, ...] = ()

    @classmethod
    def from_mapping(cls, data: dict[str, Any] | None) -> JudgeInjection | None:
        if not data:
            return None
        scores_raw = data.get("dimension_scores") or {}
        scores: tuple[tuple[str, str], ...] = ()
        if isinstance(scores_raw, dict):
            scores = tuple((str(k), str(v)) for k, v in scores_raw.items())
        conf = data.get("confidence")
        refs = data.get("evidence_refs")
        return cls(
            confidence=float(conf) if conf is not None else None,
            dimension_scores=scores,
            reason_codes=tuple(str(c) for c in (data.get("reason_codes") or [])),
            recommended_action=(
                str(data["recommended_action"])
                if data.get("recommended_action") is not None
                else None
            ),
            evidence_refs=tuple(str(r) for r in (refs or [])),
        )


@dataclass(frozen=True, slots=True)
class JudgeInput:
    """Input for explain/transfer Judge (no chain-of-thought)."""

    layer: str
    rubric_version: str
    learner_response: str = ""
    evidence_refs: tuple[str, ...] = ()
    transfer_evidence_refs: tuple[str, ...] = ()
    can_do_verdict: RuleVerdict | None = None
    injection: JudgeInjection | None = None
    rubric_criterion: str | None = None

    def __post_init__(self) -> None:
        if self.layer not in {LAYER_CAN_EXPLAIN, LAYER_CAN_TRANSFER}:
            raise ValueError(
                f"JudgeInput.layer must be can_explain|can_transfer, got {self.layer!r}"
            )


@dataclass(frozen=True, slots=True)
class JudgeOutput:
    """Structured Judge result — architecture 01 §7.2. Never stores CoT."""

    rubric_version: str
    dimension_scores: tuple[tuple[str, str], ...]
    evidence_refs: tuple[str, ...]
    reason_codes: tuple[str, ...]
    confidence: float | None
    recommended_action: str
    layer: str

    def score_for(self, layer: str) -> str:
        for key, value in self.dimension_scores:
            if key == layer:
                return value
        return SCORE_NOT_ASSESSED

    def to_dict(self) -> dict[str, Any]:
        return {
            "rubric_version": self.rubric_version,
            "dimension_scores": dict(self.dimension_scores),
            "evidence_refs": list(self.evidence_refs),
            "reason_codes": list(self.reason_codes),
            "confidence": self.confidence,
            "recommended_action": self.recommended_action,
            "layer": self.layer,
        }


@dataclass(frozen=True, slots=True)
class JudgeMasteryGateResult:
    """Application gate: provisional evidence only; mastery never granted in T5.2."""

    judge_output: JudgeOutput
    mastery_granted: bool = False
    evidence_written: bool = False
    evidence_candidate: EvidenceCandidate | None = None
    error_code: str | None = None
    gate_passed: bool = False

    def to_dict(self) -> dict[str, Any]:
        return {
            "judge_output": self.judge_output.to_dict(),
            "mastery_granted": False,
            "evidence_written": self.evidence_written,
            "evidence_candidate": (
                self.evidence_candidate.to_dict()
                if self.evidence_candidate is not None
                else None
            ),
            "error_code": self.error_code,
            "gate_passed": self.gate_passed,
            "recommended_action": self.judge_output.recommended_action,
        }
