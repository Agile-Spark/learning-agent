"""T3.1 curriculum models, import, GET APIs, plan bridge."""

from __future__ import annotations

import copy
import os
import uuid
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest
import yaml
from fastapi.testclient import TestClient

from app.application.curriculum_service import CurriculumService
from app.core.auth import CSRF_HEADER
from app.core.config import get_settings
from app.core.curriculum import get_curriculum_store, reset_curriculum_store_for_tests
from app.core.goals import reset_goal_store_for_tests
from app.core.profiles import reset_profile_store_for_tests
from app.core.rate_limit import reset_login_rate_limiter_for_tests
from app.core.session import MemorySessionStore, reset_session_store_for_tests
from app.core.users import reset_user_store_for_tests
from app.domain.curriculum.catalog_adapter import resolve_published_course
from app.domain.curriculum.import_package import parse_package
from app.domain.curriculum.status import CourseVersionStatus
from app.domain.curriculum.validation import CurriculumValidationError
from app.domain.plan.catalog_v0_mock import COURSES_BY_ID
from app.main import create_app

CONTENT_DIR = Path(__file__).resolve().parents[1] / "content" / "courses"
SAMPLE_FILES = (
    CONTENT_DIR / "c1_llm_v0.yaml",
    CONTENT_DIR / "c2_rag_v0.yaml",
    CONTENT_DIR / "c3_agent_v0.yaml",
)


@pytest.fixture()
def client() -> Iterator[TestClient]:
    get_settings.cache_clear()
    os.environ.setdefault("APP_ENV", "development")
    os.environ.pop("REDIS_URL", None)
    get_settings.cache_clear()
    reset_session_store_for_tests(MemorySessionStore())
    reset_user_store_for_tests()
    reset_profile_store_for_tests()
    reset_goal_store_for_tests()
    reset_curriculum_store_for_tests()
    reset_login_rate_limiter_for_tests()
    app = create_app()
    with TestClient(app) as test_client:
        yield test_client
    get_settings.cache_clear()
    reset_session_store_for_tests(MemorySessionStore())
    reset_user_store_for_tests()
    reset_profile_store_for_tests()
    reset_goal_store_for_tests()
    reset_curriculum_store_for_tests()
    reset_login_rate_limiter_for_tests()


def _login(client: TestClient, user_id: str = "usr_curr_t31") -> str:
    response = client.post(
        "/api/v1/auth/dev/login",
        json={"user_id": user_id, "display_name": "CurrTester"},
    )
    assert response.status_code == 200
    settings = get_settings()
    csrf = client.cookies.get(settings.csrf_cookie_name)
    assert csrf
    return csrf


def _idem_key() -> str:
    return str(uuid.uuid4())


def _load_yaml(path: Path) -> dict[str, Any]:
    data = yaml.safe_load(path.read_text(encoding="utf-8"))
    assert isinstance(data, dict)
    return data


def test_import_three_courses_published() -> None:
    reset_curriculum_store_for_tests()
    service = CurriculumService()
    imported = [service.import_file(p) for p in SAMPLE_FILES]
    assert len(imported) == 3
    assert all(v.status == CourseVersionStatus.published for v in imported)
    assert {v.id for v in imported} == {
        "cv_mock_c1_llm_v0",
        "cv_mock_c2_rag_v0",
        "cv_mock_c3_agent_v0",
    }
    listed = service.list_published()
    assert len(listed) == 3
    # IDs align with frozen T2.3 catalog.
    for version in imported:
        mock = COURSES_BY_ID[version.id]
        assert {n.id for n in version.nodes} == {n.node_id for n in mock.nodes}


def test_import_rejects_cycle() -> None:
    data = _load_yaml(SAMPLE_FILES[0])
    data = copy.deepcopy(data)
    # Introduce A↔B cycle on first two nodes.
    data["nodes"][0]["prereqs"] = [data["nodes"][1]["id"]]
    data["nodes"][1]["prereqs"] = [data["nodes"][0]["id"]]
    with pytest.raises(CurriculumValidationError, match="cycle"):
        parse_package(data)


def test_import_rejects_missing_script() -> None:
    data = _load_yaml(SAMPLE_FILES[0])
    data = copy.deepcopy(data)
    del data["nodes"][0]["script"]
    with pytest.raises(CurriculumValidationError, match="script"):
        parse_package(data)


def test_import_rejects_missing_rubric() -> None:
    data = _load_yaml(SAMPLE_FILES[0])
    data = copy.deepcopy(data)
    del data["nodes"][2]["rubric"]
    with pytest.raises(CurriculumValidationError, match="rubric"):
        parse_package(data)


def test_import_rejects_unknown_prereq() -> None:
    data = _load_yaml(SAMPLE_FILES[0])
    data = copy.deepcopy(data)
    data["nodes"][0]["prereqs"] = ["sk_does_not_exist"]
    with pytest.raises(CurriculumValidationError, match="unknown prereq"):
        parse_package(data)


def test_get_courses_api(client: TestClient) -> None:
    _login(client)
    empty = client.get("/api/v1/courses")
    assert empty.status_code == 200
    assert empty.json()["total"] == 0

    service = CurriculumService()
    for path in SAMPLE_FILES:
        service.import_file(path)

    listed = client.get("/api/v1/courses")
    assert listed.status_code == 200
    body = listed.json()
    assert body["total"] == 3
    ids = {item["id"] for item in body["items"]}
    assert ids == {
        "cv_mock_c1_llm_v0",
        "cv_mock_c2_rag_v0",
        "cv_mock_c3_agent_v0",
    }

    detail = client.get("/api/v1/courses/cv_mock_c1_llm_v0")
    assert detail.status_code == 200
    payload = detail.json()
    assert payload["status"] == "published"
    assert payload["content_status"] == "t32_accepted"
    assert payload["node_count"] == 5
    assert len(payload["nodes"]) == 5
    assert payload["nodes"][0]["script_id"] in payload["scripts"]
    assert payload["nodes"][0]["rubric_id"] in payload["rubrics"]

    missing = client.get("/api/v1/courses/cv_does_not_exist")
    assert missing.status_code == 404
    assert missing.json()["error"]["code"] == "NOT_FOUND"


def test_get_courses_requires_auth(client: TestClient) -> None:
    response = client.get("/api/v1/courses")
    assert response.status_code == 401


def test_resolve_prefers_store_over_mock() -> None:
    reset_curriculum_store_for_tests()
    # Empty store → mock fallback.
    fallback = resolve_published_course("cv_mock_c1_llm_v0")
    assert fallback is not None
    assert fallback.course_version_id == "cv_mock_c1_llm_v0"

    service = CurriculumService()
    imported = service.import_file(SAMPLE_FILES[0])
    # Mutate title via re-import with override to prove store wins.
    data = _load_yaml(SAMPLE_FILES[0])
    data = copy.deepcopy(data)
    data["course"]["title"] = "C1 from CurriculumStore"
    data["version"]["title"] = "C1 from CurriculumStore"
    store_version = parse_package(data)
    get_curriculum_store().put_version(store_version)

    resolved = resolve_published_course("cv_mock_c1_llm_v0")
    assert resolved is not None
    assert resolved.title == "C1 from CurriculumStore"
    assert imported.id == resolved.course_version_id


def test_plan_confirm_compatible_after_import(client: TestClient) -> None:
    """Smoke: import C3 package then confirm plan still locks same course_version_id."""
    csrf = _login(client)
    CurriculumService().import_file(CONTENT_DIR / "c3_agent_v0.yaml")

    created = client.post(
        "/api/v1/goals",
        headers={CSRF_HEADER: csrf, "Idempotency-Key": _idem_key()},
        json={"raw_text": "Learn LangGraph agents"},
    )
    assert created.status_code == 201
    goal_id = created.json()["id"]

    clarify = client.post(
        f"/api/v1/goals/{goal_id}/clarify",
        headers={CSRF_HEADER: csrf, "Idempotency-Key": _idem_key()},
        json={"answers": {"tech_topic": "LangGraph"}},
    )
    assert clarify.status_code == 200

    start = client.get(f"/api/v1/goals/{goal_id}/diagnostic")
    assert start.status_code == 200
    answers = [
        ("dq_v0_01", {"kind": "mcq", "option_id": "A"}),
        ("dq_v0_02", {"kind": "mcq", "option_id": "A"}),
        ("dq_v0_03", {"kind": "mcq", "option_id": "A"}),
        (
            "dq_v0_04",
            {
                "kind": "short_text",
                "text": "先检查 schema 校验与 max_tokens 截断，再看 prompt。",
            },
        ),
    ]
    last = None
    for qid, ans in answers:
        last = client.post(
            f"/api/v1/goals/{goal_id}/diagnostic/answers",
            headers={CSRF_HEADER: csrf, "Idempotency-Key": _idem_key()},
            json={"question_id": qid, "answer": ans},
        )
        assert last.status_code == 200
    assert last is not None
    assert last.json()["goal_status"] == "plan_ready"

    plan = client.get(f"/api/v1/goals/{goal_id}/plan")
    assert plan.status_code == 200
    plan_body = plan.json()
    assert plan_body["plan"]["course_version_id"] == "cv_mock_c3_agent_v0"
    assert plan_body["plan"]["path"]["node_count"] == 5
    # Store-backed title should surface after import.
    assert "C3" in plan_body["plan"]["course_title"]

    confirm = client.post(
        f"/api/v1/goals/{goal_id}/plan/confirm",
        headers={CSRF_HEADER: csrf, "Idempotency-Key": _idem_key()},
        json={"course_version_id": "cv_mock_c3_agent_v0"},
    )
    assert confirm.status_code == 200
    assert confirm.json()["course_version_id"] == "cv_mock_c3_agent_v0"
    assert confirm.json()["goal_status"] == "active"
