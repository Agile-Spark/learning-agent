"""T8.1 data rights — export / deletion / IDOR download / write freeze."""

from __future__ import annotations

import json
import os
import uuid
from collections.abc import Iterator
from datetime import UTC, datetime, timedelta

import pytest
from fastapi.testclient import TestClient

from app.application.data_rights_service import reset_data_rights_service_for_tests
from app.application.practice_service import (
    PracticeService,
    reset_practice_service_for_tests,
)
from app.core.auth import CSRF_HEADER
from app.core.badges import reset_badge_store_for_tests
from app.core.classroom import reset_classroom_stores_for_tests
from app.core.config import get_settings
from app.core.data_rights import (
    EVENT_DELETION_COMPLETED,
    get_data_rights_store,
    reset_data_rights_store_for_tests,
)
from app.core.evidence import reset_evidence_store_for_tests
from app.core.goals import get_goal_store, reset_goal_store_for_tests
from app.core.jobs import reset_job_store_for_tests
from app.core.mastery import reset_mastery_stores_for_tests
from app.core.practice import get_practice_store, reset_practice_store_for_tests
from app.core.profiles import get_profile_store, reset_profile_store_for_tests
from app.core.project import reset_project_store_for_tests
from app.core.rate_limit import reset_login_rate_limiter_for_tests
from app.core.sandbox_quota import reset_sandbox_quota_gate_for_tests
from app.core.session import MemorySessionStore, reset_session_store_for_tests
from app.core.users import get_user_store, reset_user_store_for_tests
from app.main import create_app
from tests.helpers.auth import login_as


@pytest.fixture()
def client() -> Iterator[TestClient]:
    get_settings.cache_clear()
    os.environ.setdefault("APP_ENV", "development")
    os.environ["PERSISTENCE_STRICT"] = "false"
    os.environ.pop("REDIS_URL", None)
    os.environ.pop("DATABASE_URL", None)
    os.environ["DATA_RIGHTS_INLINE_PROCESS"] = "true"
    os.environ["DATA_EXPORT_DOWNLOAD_TTL_SECONDS"] = "900"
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
    reset_badge_store_for_tests()
    reset_project_store_for_tests()
    reset_mastery_stores_for_tests()
    reset_data_rights_store_for_tests()
    reset_data_rights_service_for_tests()
    reset_practice_service_for_tests(PracticeService())
    reset_login_rate_limiter_for_tests()
    app = create_app()
    with TestClient(app) as test_client:
        yield test_client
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
    reset_badge_store_for_tests()
    reset_project_store_for_tests()
    reset_mastery_stores_for_tests()
    reset_data_rights_store_for_tests()
    reset_data_rights_service_for_tests()
    reset_practice_service_for_tests()
    reset_login_rate_limiter_for_tests()


def _login(client: TestClient, user_id: str = "usr_t81") -> str:
    return login_as(client, user_id=user_id)


def _idem_key() -> str:
    return str(uuid.uuid4())


def test_export_202_download_and_package_omits_secrets(client: TestClient) -> None:
    csrf = _login(client, "usr_export")
    # Seed profile + practice metadata
    role = client.put(
        "/api/v2/me/profile/role",
        headers={CSRF_HEADER: csrf},
        json={"preset": "backend_developer"},
    )
    assert role.status_code == 200
    created = client.post(
        "/api/v2/practices",
        headers={CSRF_HEADER: csrf, "Idempotency-Key": _idem_key()},
        json={"title": "export-me", "language": "python"},
    )
    assert created.status_code == 201

    export = client.post(
        "/api/v2/me/data-rights/export",
        headers={CSRF_HEADER: csrf, "Idempotency-Key": _idem_key()},
    )
    assert export.status_code == 202
    body = export.json()
    assert body["kind"] == "export"
    assert body["status"] == "completed"
    assert body["storage_mode"] == "process_local_simulation"
    assert body["download_available"] is True
    request_id = body["id"]

    status = client.get(f"/api/v2/me/data-rights/requests/{request_id}")
    assert status.status_code == 200
    assert status.json()["status"] == "completed"

    dl = client.get(f"/api/v2/me/data-rights/requests/{request_id}/download")
    assert dl.status_code == 200
    assert "application/json" in dl.headers.get("content-type", "")
    assert "no-store" in dl.headers.get("cache-control", "")
    package = dl.json()
    assert package["schema_version"] == 1
    assert package["user"]["user_id"] == "usr_export"
    assert any(p["title"] == "export-me" for p in package["practices"])
    raw = dl.content.decode("utf-8")
    assert "la_session" not in raw
    assert "csrf" not in raw.lower() or "csrf_secret" not in raw
    assert "E2B_API_KEY" not in raw
    # Download URL must not require query token
    assert "?" not in str(dl.request.url) or "token=" not in str(dl.request.url)


def test_export_idor_cross_user_download_404(client: TestClient) -> None:
    csrf_a = _login(client, "usr_a")
    export = client.post(
        "/api/v2/me/data-rights/export",
        headers={CSRF_HEADER: csrf_a, "Idempotency-Key": _idem_key()},
    )
    assert export.status_code == 202
    request_id = export.json()["id"]

    # Switch to user B (new client session)
    client.cookies.clear()
    csrf_b = _login(client, "usr_b")
    _ = csrf_b
    status = client.get(f"/api/v2/me/data-rights/requests/{request_id}")
    assert status.status_code == 404
    assert status.json()["error"]["code"] == "NOT_FOUND"

    dl = client.get(f"/api/v2/me/data-rights/requests/{request_id}/download")
    assert dl.status_code == 404
    assert dl.json()["error"]["code"] == "NOT_FOUND"


def test_export_download_ttl_expired(client: TestClient) -> None:
    from dataclasses import replace

    csrf = _login(client, "usr_ttl")
    export = client.post(
        "/api/v2/me/data-rights/export",
        headers={CSRF_HEADER: csrf, "Idempotency-Key": _idem_key()},
    )
    assert export.status_code == 202
    request_id = export.json()["id"]
    store = get_data_rights_store()
    fresh = store.get(request_id)
    assert fresh is not None
    store.put(
        replace(
            fresh,
            download_expires_at=datetime.now(UTC) - timedelta(minutes=1),
        )
    )
    dl = client.get(f"/api/v2/me/data-rights/requests/{request_id}/download")
    assert dl.status_code == 404
    assert dl.json()["error"]["details"].get("reason") == "download_ttl_expired"


def test_export_csrf_and_idempotency(client: TestClient) -> None:
    csrf = _login(client, "usr_idem")
    key = _idem_key()
    missing = client.post(
        "/api/v2/me/data-rights/export",
        headers={"Idempotency-Key": key},
    )
    assert missing.status_code == 403
    assert missing.json()["error"]["code"] == "CSRF_FAILED"

    first = client.post(
        "/api/v2/me/data-rights/export",
        headers={CSRF_HEADER: csrf, "Idempotency-Key": key},
    )
    assert first.status_code == 202
    second = client.post(
        "/api/v2/me/data-rights/export",
        headers={CSRF_HEADER: csrf, "Idempotency-Key": key},
    )
    assert second.status_code == 202
    assert second.json()["id"] == first.json()["id"]


def test_deletion_confirm_freeze_purge_and_event(client: TestClient) -> None:
    csrf = _login(client, "usr_del")
    client.put(
        "/api/v2/me/profile/role",
        headers={CSRF_HEADER: csrf},
        json={"preset": "ai_developer"},
    )
    goal = client.post(
        "/api/v2/goals",
        headers={CSRF_HEADER: csrf, "Idempotency-Key": _idem_key()},
        json={"raw_text": "learn python backends"},
    )
    assert goal.status_code == 201
    goal_id = goal.json()["id"]
    practice = client.post(
        "/api/v2/practices",
        headers={CSRF_HEADER: csrf, "Idempotency-Key": _idem_key()},
        json={"title": "to-purge", "language": "python"},
    )
    assert practice.status_code == 201

    bad_confirm = client.post(
        "/api/v2/me/data-rights/deletion",
        headers={CSRF_HEADER: csrf, "Idempotency-Key": _idem_key()},
        json={"confirm": "please"},
    )
    assert bad_confirm.status_code == 400

    deletion = client.post(
        "/api/v2/me/data-rights/deletion",
        headers={CSRF_HEADER: csrf, "Idempotency-Key": _idem_key()},
        json={"confirm": "DELETE"},
    )
    assert deletion.status_code == 202
    body = deletion.json()
    assert body["kind"] == "deletion"
    assert body["status"] == "completed"
    assert "72h" in (body.get("message") or "")
    request_id = body["id"]

    # Progress still readable while session alive (anonymized user, session revoked?)
    # Inline deletion revokes sessions — subsequent authed calls may 401.
    store = get_data_rights_store()
    record = store.get(request_id)
    assert record is not None
    assert record.status == "completed"
    assert record.proof is not None
    assert record.proof["event"] == EVENT_DELETION_COMPLETED
    assert "subject_hash" in record.proof
    # No payload原文 in proof
    proof_raw = json.dumps(record.proof)
    assert "learn python" not in proof_raw
    assert "to-purge" not in proof_raw

    outbox = store.list_outbox()
    assert any(e.get("event") == EVENT_DELETION_COMPLETED for e in outbox)

    assert get_goal_store().get(goal_id) is None
    assert get_practice_store().list_sessions_for_user("usr_del")[0] == []
    assert get_profile_store().get("usr_del") is None
    user = get_user_store().get("usr_del")
    assert user is not None
    assert user.display_name is None
    assert user.email is None
    assert store.is_deletion_in_progress("usr_del")

    # Re-login same id should still be frozen for writes
    client.cookies.clear()
    csrf2 = _login(client, "usr_del")
    blocked = client.post(
        "/api/v2/goals",
        headers={CSRF_HEADER: csrf2, "Idempotency-Key": _idem_key()},
        json={"raw_text": "should freeze"},
    )
    assert blocked.status_code == 409
    assert blocked.json()["error"]["code"] == "DELETION_IN_PROGRESS"

    practice_blocked = client.post(
        "/api/v2/practices",
        headers={CSRF_HEADER: csrf2, "Idempotency-Key": _idem_key()},
        json={"title": "nope", "language": "python"},
    )
    assert practice_blocked.status_code == 409
    assert practice_blocked.json()["error"]["code"] == "DELETION_IN_PROGRESS"

    # DEF-T81-01: profile writes must also freeze under deletion.
    profile_blocked = client.put(
        "/api/v2/me/profile/role",
        headers={CSRF_HEADER: csrf2},
        json={"preset": "ai_developer"},
    )
    assert profile_blocked.status_code == 409
    assert profile_blocked.json()["error"]["code"] == "DELETION_IN_PROGRESS"


def test_openapi_includes_data_rights_paths(client: TestClient) -> None:
    schema = client.get("/openapi.json").json()
    paths = schema["paths"]
    assert "/api/v2/me/data-rights/export" in paths
    assert "post" in paths["/api/v2/me/data-rights/export"]
    assert paths["/api/v2/me/data-rights/export"]["post"]["responses"].get("202") is not None
    assert "/api/v2/me/data-rights/deletion" in paths
    assert "/api/v2/me/data-rights/requests/{request_id}/download" in paths
    statuses = schema["components"]["schemas"]["DataRequestStatus"]["enum"]
    assert "completed" in statuses
    assert "ready" not in statuses
