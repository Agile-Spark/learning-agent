"""T5.1 can_do rule engine tests — hard gate: model cannot override rule failure."""

from __future__ import annotations

import os
import uuid
from collections.abc import Iterator

import pytest
from fastapi.testclient import TestClient

from app.application.classroom_service import (
    ClassroomService,
    reset_classroom_service_for_tests,
)
from app.application.practice_service import (
    PracticeService,
    reset_practice_service_for_tests,
)
from app.core.auth import CSRF_HEADER
from app.core.classroom import (
    get_mastery_store,
    reset_classroom_stores_for_tests,
)
from app.core.config import get_settings
from app.core.evidence import get_evidence_store, reset_evidence_store_for_tests
from app.core.goals import reset_goal_store_for_tests
from app.core.jobs import reset_job_store_for_tests
from app.core.practice import get_practice_store, reset_practice_store_for_tests
from app.core.profiles import reset_profile_store_for_tests
from app.core.rate_limit import reset_login_rate_limiter_for_tests
from app.core.sandbox_quota import reset_sandbox_quota_gate_for_tests
from app.core.session import MemorySessionStore, reset_session_store_for_tests
from app.core.users import reset_user_store_for_tests
from app.domain.assessment.engine import (
    cannot_override_with_model,
    evaluate_can_do,
)
from app.domain.assessment.models import (
    REASON_RULE_PRIORITY,
    ExpectedOutputCheck,
    ModelSuggestion,
    OptionChoiceCheck,
    RuleEvalInput,
    SandboxTestResult,
)
from app.main import create_app
from tests.helpers.auth import login_as
from tests.helpers.sandbox_double import IsolatedFixtureSandbox


@pytest.fixture()
def client() -> Iterator[TestClient]:
    get_settings.cache_clear()
    os.environ.setdefault("APP_ENV", "development")
    os.environ["PERSISTENCE_STRICT"] = "false"
    os.environ.pop("REDIS_URL", None)
    os.environ.pop("DATABASE_URL", None)
    os.environ["SANDBOX_NEW_JOBS_ENABLED"] = "true"
    os.environ["SANDBOX_INLINE_WORKER"] = "true"
    get_settings.cache_clear()
    reset_session_store_for_tests(MemorySessionStore())
    reset_user_store_for_tests()
    reset_profile_store_for_tests()
    reset_goal_store_for_tests()
    reset_classroom_stores_for_tests()
    reset_evidence_store_for_tests()
    reset_practice_store_for_tests()
    reset_job_store_for_tests()
    reset_sandbox_quota_gate_for_tests()
    reset_classroom_service_for_tests(ClassroomService())
    reset_practice_service_for_tests(
        PracticeService(sandbox=IsolatedFixtureSandbox())
    )
    reset_login_rate_limiter_for_tests()
    app = create_app()
    with TestClient(app) as test_client:
        yield test_client
    os.environ.pop("SANDBOX_NEW_JOBS_ENABLED", None)
    os.environ.pop("SANDBOX_INLINE_WORKER", None)
    get_settings.cache_clear()
    reset_session_store_for_tests(MemorySessionStore())
    reset_user_store_for_tests()
    reset_profile_store_for_tests()
    reset_goal_store_for_tests()
    reset_classroom_stores_for_tests()
    reset_evidence_store_for_tests()
    reset_practice_store_for_tests()
    reset_job_store_for_tests()
    reset_sandbox_quota_gate_for_tests()
    reset_classroom_service_for_tests()
    reset_practice_service_for_tests()
    reset_login_rate_limiter_for_tests()


def _login(client: TestClient, user_id: str = "usr_t51") -> str:
    return login_as(client, user_id=user_id)


def _idem_key() -> str:
    return str(uuid.uuid4())


# --- Domain hard-acceptance ---


def test_rule_failure_cannot_be_overridden_by_model() -> None:
    """Hard acceptance: failed tests stay fail even if model says pass."""
    submission = RuleEvalInput(
        test_results=(
            SandboxTestResult(test_id="t_ok", passed=True),
            SandboxTestResult(test_id="t_bad", passed=False, message="boom"),
        )
    )
    verdict = evaluate_can_do(submission)
    assert verdict.passed is False
    assert any(c.check_id == "t_bad" for c in verdict.failed_checks)

    gated = cannot_override_with_model(
        verdict,
        ModelSuggestion(
            passed=True,
            dimension_scores=(("can_do", "pass"),),
            confidence=0.99,
            reason_codes=("MODEL_LOOKS_FINE",),
        ),
    )
    assert gated.passed is False
    assert REASON_RULE_PRIORITY in gated.reason_codes
    assert any(c.check_id == "t_bad" for c in gated.failed_checks)


def test_any_failed_test_case_fails_overall() -> None:
    submission = RuleEvalInput(
        test_results=(
            SandboxTestResult(test_id="a", passed=True),
            SandboxTestResult(test_id="b", passed=False),
            SandboxTestResult(test_id="c", passed=True),
        )
    )
    verdict = evaluate_can_do(submission)
    assert verdict.passed is False
    assert len(verdict.failed_checks) == 1
    assert verdict.failed_checks[0].check_id == "b"


def test_expected_output_and_option_choice() -> None:
    ok = evaluate_can_do(
        RuleEvalInput(
            expected_outputs=(
                ExpectedOutputCheck(
                    check_id="eo",
                    expected="Hello  World",
                    actual="  hello world ",
                    normalize=True,
                ),
            ),
            option_choices=(
                OptionChoiceCheck(
                    check_id="mcq",
                    selected_option_id="opt_b",
                    correct_option_id="opt_b",
                ),
            ),
        )
    )
    assert ok.passed is True

    bad = evaluate_can_do(
        RuleEvalInput(
            option_choices=(
                OptionChoiceCheck(
                    check_id="mcq",
                    selected_option_id="opt_a",
                    correct_option_id="opt_b",
                ),
            )
        )
    )
    assert bad.passed is False
    gated = cannot_override_with_model(bad, ModelSuggestion(passed=True))
    assert gated.passed is False
    assert REASON_RULE_PRIORITY in gated.reason_codes


# --- Practice API ---


def test_practice_pass_writes_can_do_evidence_candidate(client: TestClient) -> None:
    csrf = _login(client)
    mastery_before = get_mastery_store().write_count

    created = client.post(
        "/api/v2/practices",
        headers={CSRF_HEADER: csrf, "Idempotency-Key": _idem_key()},
        json={
            "title": "can_do smoke",
            "goal_id": "goal_demo",
            "node_id": "sk_c1_01_api_call",
        },
    )
    assert created.status_code == 201
    practice_id = created.json()["id"]

    run = client.post(
        f"/api/v2/practices/{practice_id}/runs",
        headers={CSRF_HEADER: csrf, "Idempotency-Key": _idem_key()},
        json={
            "rule_eval": {
                "test_results": [
                    {"test_id": "t1", "passed": True},
                    {"test_id": "t2", "passed": True},
                ]
            }
        },
    )
    assert run.status_code == 202
    body = run.json()
    assert body["status"] == "succeeded"
    assert body["event_type"] == "practice.sandbox_result_recorded"
    assert body["verdict"]["passed"] is True
    assert body["evidence_candidate_id"]
    assert body["mastery_updated"] is False
    assert body["skip_allowed"] is False
    assert body["evidence_candidate"]["status"] == "provisional"
    assert body["evidence_candidate"]["layer"] == "can_do"
    assert body["evidence_candidate"]["mastered"] is False

    evidence = get_evidence_store().get(body["evidence_candidate_id"])
    assert evidence is not None
    assert evidence.layer == "can_do"
    assert get_mastery_store().write_count == mastery_before

    events = get_practice_store().list_events()
    assert any(e.get("event_type") == "practice.sandbox_result_recorded" for e in events)
    assert any(e.get("event_type") == "sandbox_run_updated" for e in events)


def test_practice_fail_no_can_do_evidence_no_mastery(client: TestClient) -> None:
    csrf = _login(client)
    mastery_before = get_mastery_store().write_count
    evidence_before = len(get_evidence_store().list_can_do_candidates())

    created = client.post(
        "/api/v2/practices",
        headers={CSRF_HEADER: csrf, "Idempotency-Key": _idem_key()},
        json={"title": "fail case"},
    )
    assert created.status_code == 201
    practice_id = created.json()["id"]

    run = client.post(
        f"/api/v2/practices/{practice_id}/runs",
        headers={CSRF_HEADER: csrf, "Idempotency-Key": _idem_key()},
        json={
            "rule_eval": {
                "test_results": [
                    {"test_id": "ok", "passed": True},
                    {"test_id": "bad", "passed": False, "message": "assert fail"},
                ]
            },
            "model_suggestion": {
                "passed": True,
                "dimension_scores": {"can_do": "pass"},
                "confidence": 0.95,
            },
        },
    )
    assert run.status_code == 202
    body = run.json()
    assert body["status"] == "failed"
    assert body["event_type"] == "practice.failed_no_mastery"
    assert body["verdict"]["passed"] is False
    assert "RULE_PRIORITY_CAN_DO" in body["verdict"]["reason_codes"]
    assert body["evidence_candidate_id"] is None
    assert body["mastery_updated"] is False
    assert get_mastery_store().write_count == mastery_before
    assert (
        len(get_evidence_store().list_can_do_candidates()) == evidence_before
    )


def test_practice_get_run_roundtrip(client: TestClient) -> None:
    csrf = _login(client)
    created = client.post(
        "/api/v2/practices",
        headers={CSRF_HEADER: csrf, "Idempotency-Key": _idem_key()},
        json={"title": "roundtrip"},
    )
    practice_id = created.json()["id"]
    run = client.post(
        f"/api/v2/practices/{practice_id}/runs",
        headers={CSRF_HEADER: csrf, "Idempotency-Key": _idem_key()},
        json={
            "rule_eval": {
                "expected_output": {
                    "expected": "42",
                    "actual": "42",
                    "normalize": False,
                }
            }
        },
    )
    run_id = run.json()["id"]
    assert run.status_code == 202
    got = client.get(f"/api/v2/practices/{practice_id}/runs/{run_id}")
    assert got.status_code == 200
    assert got.json()["id"] == run_id
    assert got.json()["verdict"]["passed"] is True
