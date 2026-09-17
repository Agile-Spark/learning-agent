"""Deterministic can_do rule engine (architecture 01 §7.1).

stdout / model suggestions are never treated as instructions. Failed tests
cannot be overridden by Judge or Fake model pass claims.
"""

from __future__ import annotations

import re

from app.domain.assessment.models import (
    REASON_CAN_DO_PASS,
    REASON_EXPECTED_OUTPUT_MISMATCH,
    REASON_NO_CHECKS,
    REASON_OPTION_MISMATCH,
    REASON_RULE_PRIORITY,
    REASON_TEST_CASE_FAILED,
    ExpectedOutputCheck,
    FailedCheck,
    ModelSuggestion,
    OptionChoiceCheck,
    RuleEvalInput,
    RuleVerdict,
    SandboxTestResult,
)

_WS_RE = re.compile(r"\s+")


def normalize_output(value: str) -> str:
    """Normalize for expected_output comparison (strip, collapse WS, casefold)."""
    return _WS_RE.sub(" ", value.strip()).casefold()


def _check_expected_output(item: ExpectedOutputCheck) -> FailedCheck | None:
    expected = item.expected
    actual = item.actual
    if item.normalize:
        expected = normalize_output(expected)
        actual = normalize_output(actual)
    if expected == actual:
        return None
    return FailedCheck(
        check_id=item.check_id,
        reason_code=REASON_EXPECTED_OUTPUT_MISMATCH,
        detail="actual output does not match expected",
    )


def _check_option(item: OptionChoiceCheck) -> FailedCheck | None:
    if item.selected_option_id == item.correct_option_id:
        return None
    return FailedCheck(
        check_id=item.check_id,
        reason_code=REASON_OPTION_MISMATCH,
        detail=(
            f"selected={item.selected_option_id!r} "
            f"correct={item.correct_option_id!r}"
        ),
    )


def _check_test_case(item: SandboxTestResult) -> FailedCheck | None:
    if item.passed:
        return None
    return FailedCheck(
        check_id=item.test_id,
        reason_code=REASON_TEST_CASE_FAILED,
        detail=item.message or "test case failed",
    )


def evaluate_can_do(submission: RuleEvalInput) -> RuleVerdict:
    """Run all deterministic can_do checks. Any failure → overall fail.

    Empty submission (no checks) fails closed with ``NO_CHECKS_PROVIDED``.
    """
    failures: list[FailedCheck] = []
    reasons: list[str] = []

    if not submission.has_any_check():
        return RuleVerdict(
            passed=False,
            failed_checks=(
                FailedCheck(
                    check_id="submission",
                    reason_code=REASON_NO_CHECKS,
                    detail="rule_eval requires at least one check",
                ),
            ),
            reason_codes=(REASON_NO_CHECKS,),
        )

    for expected in submission.expected_outputs:
        failed = _check_expected_output(expected)
        if failed is not None:
            failures.append(failed)
            reasons.append(failed.reason_code)

    for choice in submission.option_choices:
        failed = _check_option(choice)
        if failed is not None:
            failures.append(failed)
            reasons.append(failed.reason_code)

    # Any test failure → overall fail (hard acceptance criterion).
    for case in submission.test_results:
        failed = _check_test_case(case)
        if failed is not None:
            failures.append(failed)
            reasons.append(failed.reason_code)

    if failures:
        # Deduplicate reason codes while preserving order.
        uniq = tuple(dict.fromkeys(reasons))
        return RuleVerdict(
            passed=False,
            failed_checks=tuple(failures),
            reason_codes=uniq,
        )

    return RuleVerdict(
        passed=True,
        failed_checks=(),
        reason_codes=(REASON_CAN_DO_PASS,),
    )


def cannot_override_with_model(
    verdict: RuleVerdict,
    model_suggestion: ModelSuggestion | None = None,
) -> RuleVerdict:
    """Hard gate: rule failure cannot be washed by model/Judge pass.

    When rules failed and the model claims pass (or can_do=pass in scores),
    keep ``passed=False`` and append audit code ``RULE_PRIORITY_CAN_DO``.
    """
    if verdict.passed:
        return verdict

    model_claims_pass = False
    if model_suggestion is not None:
        if model_suggestion.passed is True:
            model_claims_pass = True
        for key, value in model_suggestion.dimension_scores:
            if key == "can_do" and str(value).lower() in {"pass", "passed", "true"}:
                model_claims_pass = True
                break

    if not model_claims_pass:
        return verdict

    codes = tuple(
        dict.fromkeys([*verdict.reason_codes, REASON_RULE_PRIORITY])
    )
    return RuleVerdict(
        passed=False,
        failed_checks=verdict.failed_checks,
        reason_codes=codes,
    )


def resolve_check_passed(
    *,
    rule_eval: RuleEvalInput | None,
    model_suggestion: ModelSuggestion | None,
    fixture_marker_passed: bool,
) -> tuple[bool, RuleVerdict | None]:
    """Classroom hook: prefer rule engine when payload present; else fixture.

    Returns ``(passed, verdict_or_none)``. Fixture path returns ``None`` verdict
    so Dial tests keep using ``__CHECK_PASS__`` without inventing rule evidence.
    """
    if rule_eval is not None:
        raw = evaluate_can_do(rule_eval)
        gated = cannot_override_with_model(raw, model_suggestion)
        return gated.passed, gated
    return fixture_marker_passed, None
