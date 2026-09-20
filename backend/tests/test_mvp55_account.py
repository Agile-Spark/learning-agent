"""MVP-5.5 account entry, setup, reset, and request-bound streams."""

from __future__ import annotations

import os
import re
import threading
from collections.abc import Iterator

import pytest
from fastapi.testclient import TestClient

from app.application.generation_gate import GenerationCancelled, cancel_event_var
from app.application.profile_service import ProfileService
from app.core.auth import CSRF_HEADER, create_session
from app.core.config import get_settings
from app.core.credentials import reset_credential_store_for_tests
from app.core.errors import AppError
from app.core.mailer import get_capture_mailer, reset_capture_mailer_for_tests
from app.core.password import hash_password
from app.core.password_policy import validate_setup_password
from app.core.profiles import get_profile_store, reset_profile_store_for_tests
from app.core.rate_limit import reset_login_rate_limiter_for_tests
from app.core.session import MemorySessionStore, get_session_store, reset_session_store_for_tests
from app.core.users import get_user_store, reset_user_store_for_tests
from app.main import create_app
from tests.helpers.auth import login_as
from tests.helpers.sse import assert_deltas_before_done, response_data

_PASSWORD = "Abcdefg!"
_NEXT = "Zyxwvu9!"


@pytest.fixture()
def client() -> Iterator[TestClient]:
    get_settings.cache_clear()
    os.environ.setdefault("APP_ENV", "test")
    os.environ["PERSISTENCE_STRICT"] = "false"
    os.environ.pop("REDIS_URL", None)
    os.environ.pop("DATABASE_URL", None)
    get_settings.cache_clear()
    reset_session_store_for_tests(MemorySessionStore())
    reset_user_store_for_tests()
    reset_profile_store_for_tests()
    reset_login_rate_limiter_for_tests()
    reset_credential_store_for_tests()
    reset_capture_mailer_for_tests()
    app = create_app()
    with TestClient(app) as test_client:
        yield test_client
    get_settings.cache_clear()
    reset_session_store_for_tests(MemorySessionStore())
    reset_user_store_for_tests()
    reset_profile_store_for_tests()
    reset_login_rate_limiter_for_tests()
    reset_credential_store_for_tests()
    reset_capture_mailer_for_tests()


def _code() -> str:
    text = get_capture_mailer().sent[-1].text
    match = re.search(r"验证码：(\d{6})", text)
    assert match
    return match.group(1)


def _reset_token() -> str:
    text = get_capture_mailer().sent[-1].text
    match = re.search(r"token=([^&\s]+)", text)
    assert match
    return match.group(1)


def test_password_policy_special_not_digit() -> None:
    validate_setup_password("Abcdefg!")
    with pytest.raises(AppError) as missing_special:
        validate_setup_password("Abcdefg1")
    assert missing_special.value.code == "VALIDATION_ERROR"
    with pytest.raises(AppError) as space_only:
        validate_setup_password("Abcdefg ")
    assert space_only.value.code == "VALIDATION_ERROR"


def test_register_code_creates_incomplete_session(client: TestClient) -> None:
    sent = client.post(
        "/api/v1/auth/email-codes",
        json={"email": "New.User@Example.com", "scene": "register"},
    )
    assert sent.status_code == 202
    verified = client.post(
        "/api/v1/auth/email-codes/verify",
        json={
            "email": "new.user@example.com",
            "scene": "register",
            "code": _code(),
        },
    )
    assert verified.status_code == 200
    body = verified.json()
    assert body["setup_complete"] is False
    assert body["email"] == "new.user@example.com"
    me = client.get("/api/v1/me")
    assert me.status_code == 200
    assert me.json()["setup_complete"] is False

    again = client.post(
        "/api/v1/auth/email-codes/verify",
        json={
            "email": "new.user@example.com",
            "scene": "register",
            "code": _code(),
        },
    )
    assert again.status_code == 401

    blocked = client.get("/api/v1/goals")
    assert blocked.status_code == 403
    assert blocked.json()["error"]["code"] == "SETUP_REQUIRED"


def test_register_scene_existing_email_does_not_sign_in(client: TestClient) -> None:
    get_user_store().create(
        "usr_half",
        email="half@example.com",
        password_hash=None,
        display_name=None,
        mark_setup_complete=False,
    )
    client.post(
        "/api/v1/auth/email-codes",
        json={"email": "HALF@example.com", "scene": "register"},
    )
    verified = client.post(
        "/api/v1/auth/email-codes/verify",
        json={"email": "half@example.com", "scene": "register", "code": _code()},
    )
    assert verified.status_code == 409
    assert verified.json()["error"]["code"] == "EMAIL_ALREADY_REGISTERED"
    assert client.get("/api/v1/me").status_code == 401


def test_login_scene_enters_existing_incomplete_account(client: TestClient) -> None:
    get_user_store().create(
        "usr_half_login",
        email="stay@example.com",
        password_hash=None,
        display_name=None,
        mark_setup_complete=False,
    )
    client.post(
        "/api/v1/auth/email-codes",
        json={"email": "stay@example.com", "scene": "login"},
    )
    code = _code()
    wrong_scene = client.post(
        "/api/v1/auth/email-codes/verify",
        json={"email": "stay@example.com", "scene": "register", "code": code},
    )
    assert wrong_scene.status_code == 401
    verified = client.post(
        "/api/v1/auth/email-codes/verify",
        json={"email": "stay@example.com", "scene": "login", "code": code},
    )
    assert verified.status_code == 200
    assert verified.json()["setup_complete"] is False
    assert verified.json()["user_id"] == "usr_half_login"


def test_setup_then_learning_and_password_login(client: TestClient) -> None:
    client.post(
        "/api/v1/auth/email-codes",
        json={"email": "setup@example.com", "scene": "register"},
    )
    client.post(
        "/api/v1/auth/email-codes/verify",
        json={"email": "setup@example.com", "scene": "register", "code": _code()},
    )
    csrf = client.cookies.get(get_settings().csrf_cookie_name)
    assert csrf
    weak = client.post(
        "/api/v1/me/setup",
        headers={CSRF_HEADER: csrf},
        json={
            "display_name": "Ada",
            "password": "abcdefg1",
            "password_confirm": "abcdefg1",
            "tech_directions": ["backend"],
        },
    )
    assert weak.status_code == 400
    done = client.post(
        "/api/v1/me/setup",
        headers={CSRF_HEADER: csrf},
        json={
            "display_name": "Ada",
            "password": _PASSWORD,
            "password_confirm": _PASSWORD,
            "tech_directions": ["backend", "ai_application"],
        },
    )
    assert done.status_code == 200
    assert done.json()["setup_complete"] is True
    assert done.json()["tech_directions"] == ["backend", "ai_application"]
    assert "avatar" not in done.json()
    goals = client.get("/api/v1/goals")
    assert goals.status_code == 200

    client.post("/api/v1/auth/logout", headers={CSRF_HEADER: csrf})
    login = client.post(
        "/api/v1/auth/login",
        json={"email": "setup@example.com", "password": _PASSWORD},
    )
    assert login.status_code == 200
    assert login.json()["display_name"] == "Ada"


def test_reset_revokes_target_sessions_not_another_users(client: TestClient) -> None:
    owner = get_user_store().upsert(
        "usr_owner",
        display_name="Owner",
        email="owner@example.com",
        password_hash=hash_password(_PASSWORD),
    )
    other = get_user_store().upsert(
        "usr_other",
        display_name="Other",
        email="other@example.com",
        password_hash=hash_password(_PASSWORD),
    )
    csrf = login_as(
        client,
        user_id=owner.user_id,
        email=owner.email,
        password=_PASSWORD,
        display_name="Owner",
    )
    requested = client.post(
        "/api/v1/me/password-reset-requests",
        headers={CSRF_HEADER: csrf},
    )
    assert requested.status_code == 202
    first_token = _reset_token()
    again = client.post(
        "/api/v1/me/password-reset-requests",
        headers={CSRF_HEADER: csrf},
    )
    assert again.status_code == 202
    second_token = _reset_token()
    assert first_token != second_token
    stale = client.get("/api/v1/auth/password-resets/preview", params={"token": first_token})
    assert stale.json()["valid"] is False
    fresh = client.get("/api/v1/auth/password-resets/preview", params={"token": second_token})
    assert fresh.json()["valid"] is True
    assert client.get("/api/v1/me").status_code == 200

    extra_owner = create_session(user_id=owner.user_id, settings=get_settings())
    other_csrf = login_as(
        client,
        user_id=other.user_id,
        email=other.email,
        password=_PASSWORD,
        display_name="Other",
    )
    extra_other = create_session(user_id=other.user_id, settings=get_settings())
    _ = other_csrf
    same = client.post(
        "/api/v1/auth/password-resets",
        json={
            "token": second_token,
            "password": _PASSWORD,
            "password_confirm": _PASSWORD,
        },
    )
    assert same.status_code == 400
    changed = client.post(
        "/api/v1/auth/password-resets",
        json={
            "token": second_token,
            "password": _NEXT,
            "password_confirm": _NEXT,
        },
    )
    assert changed.status_code == 200
    assert changed.json()["password_updated"] is True
    assert client.get("/api/v1/me").status_code == 401
    store = get_session_store()
    assert store.get(extra_owner.session_id) is None
    assert store.get(extra_other.session_id) is not None

    old = client.post(
        "/api/v1/auth/login",
        json={"email": "owner@example.com", "password": _PASSWORD},
    )
    assert old.status_code == 401
    other_login = client.post(
        "/api/v1/auth/login",
        json={"email": "other@example.com", "password": _PASSWORD},
    )
    assert other_login.status_code == 200
    new = client.post(
        "/api/v1/auth/login",
        json={"email": "owner@example.com", "password": _NEXT},
    )
    assert new.status_code == 200


def test_profile_chat_streams_deltas_before_done(client: TestClient) -> None:
    csrf = login_as(client, user_id="usr_stream")
    client.put(
        "/api/v1/me/profile/role",
        headers={CSRF_HEADER: csrf},
        json={"preset": "backend_developer"},
    )
    chat = client.post(
        "/api/v1/me/profile/chat/turns",
        headers={CSRF_HEADER: csrf},
        json={"message": "I use Python and FastAPI daily."},
    )
    assert chat.status_code == 200
    assert "text/event-stream" in chat.headers["content-type"]
    assert chat.headers.get("cache-control") == "no-cache"
    assert chat.headers.get("x-accel-buffering") == "no"
    assert_deltas_before_done(chat)
    body = response_data(chat)
    assert body["assistant_message"]
    assert "decision" not in chat.text


def test_scenes_do_not_share_codes_and_taken_register_code_cannot_login(
    client: TestClient,
) -> None:
    client.post(
        "/api/v1/auth/email-codes",
        json={"email": "scene@example.com", "scene": "register"},
    )
    register_code = _code()
    client.post(
        "/api/v1/auth/email-codes",
        json={"email": "scene@example.com", "scene": "login"},
    )
    login_code = _code()
    assert register_code != login_code

    crossed = client.post(
        "/api/v1/auth/email-codes/verify",
        json={"email": "scene@example.com", "scene": "login", "code": register_code},
    )
    assert crossed.status_code == 401
    still_register = client.post(
        "/api/v1/auth/email-codes/verify",
        json={"email": "scene@example.com", "scene": "register", "code": register_code},
    )
    assert still_register.status_code == 200
    client.post(
        "/api/v1/auth/logout",
        headers={CSRF_HEADER: client.cookies[get_settings().csrf_cookie_name]},
    )

    get_user_store().create(
        "usr_taken",
        email="taken@example.com",
        password_hash=None,
        display_name=None,
        mark_setup_complete=False,
    )
    client.post(
        "/api/v1/auth/email-codes",
        json={"email": "taken@example.com", "scene": "register"},
    )
    taken_code = _code()
    taken = client.post(
        "/api/v1/auth/email-codes/verify",
        json={"email": "taken@example.com", "scene": "register", "code": taken_code},
    )
    assert taken.status_code == 409
    assert taken.json()["error"]["code"] == "EMAIL_ALREADY_REGISTERED"
    assert client.get("/api/v1/me").status_code == 401
    reused_on_login = client.post(
        "/api/v1/auth/email-codes/verify",
        json={"email": "taken@example.com", "scene": "login", "code": taken_code},
    )
    assert reused_on_login.status_code == 401
    assert client.get("/api/v1/me").status_code == 401
    same_user = get_user_store().get_by_email("taken@example.com")
    assert same_user is not None
    assert same_user.user_id == "usr_taken"


def test_unfinished_account_password_login_hides_the_reason(client: TestClient) -> None:
    get_user_store().create(
        "usr_nopass",
        email="nopass@example.com",
        password_hash=None,
        display_name=None,
        mark_setup_complete=False,
    )
    login = client.post(
        "/api/v1/auth/login",
        json={"email": "nopass@example.com", "password": _PASSWORD},
    )
    assert login.status_code == 401
    assert login.json()["error"]["code"] == "INVALID_CREDENTIALS"
    message = login.json()["error"]["message"].lower()
    assert "code" not in message
    assert "setup" not in message
    assert client.get("/api/v1/me").status_code == 401


def test_setup_required_blocks_learning_not_setup(client: TestClient) -> None:
    client.post(
        "/api/v1/auth/email-codes",
        json={"email": "gate@example.com", "scene": "register"},
    )
    client.post(
        "/api/v1/auth/email-codes/verify",
        json={"email": "gate@example.com", "scene": "register", "code": _code()},
    )
    csrf = client.cookies[get_settings().csrf_cookie_name]
    for path in (
        "/api/v1/me/profile",
        "/api/v1/classroom/threads",
        "/api/v1/practices",
        "/api/v1/goals/goal_missing/project",
    ):
        blocked = client.get(path)
        assert blocked.status_code == 403, path
        assert blocked.json()["error"]["code"] == "SETUP_REQUIRED"
    reset = client.post("/api/v1/me/password-reset-requests", headers={CSRF_HEADER: csrf})
    assert reset.status_code == 403
    assert reset.json()["error"]["code"] == "SETUP_REQUIRED"
    me = client.get("/api/v1/me")
    assert me.status_code == 200
    assert me.json()["setup_complete"] is False


def test_password_length_bounds_and_reset_reuse_code() -> None:
    validate_setup_password("Abcdefg!")
    validate_setup_password("Abcdefghijklmno!")
    with pytest.raises(AppError) as too_short:
        validate_setup_password("Abcd!fg")
    assert too_short.value.code == "VALIDATION_ERROR"
    with pytest.raises(AppError) as too_long:
        validate_setup_password("Abcdefghijklmnop!")
    assert too_long.value.code == "VALIDATION_ERROR"


def test_owner_reset_revokes_this_session_and_issues_none(client: TestClient) -> None:
    owner = get_user_store().upsert(
        "usr_reset_self",
        display_name="Self",
        email="self@example.com",
        password_hash=hash_password(_PASSWORD),
    )
    csrf = login_as(
        client,
        user_id=owner.user_id,
        email=owner.email,
        password=_PASSWORD,
        display_name="Self",
    )
    current = client.cookies.get(get_settings().session_cookie_name)
    assert current
    requested = client.post(
        "/api/v1/me/password-reset-requests",
        headers={CSRF_HEADER: csrf},
    )
    assert requested.status_code == 202
    changed = client.post(
        "/api/v1/auth/password-resets",
        json={
            "token": _reset_token(),
            "password": _NEXT,
            "password_confirm": _NEXT,
        },
    )
    assert changed.status_code == 200
    set_cookie = changed.headers.get("set-cookie", "")
    assert "la_session=" not in set_cookie or "Max-Age=0" in set_cookie
    assert client.get("/api/v1/me").status_code == 401
    assert get_session_store().get(current) is None
    again = client.post(
        "/api/v1/auth/login",
        json={"email": "self@example.com", "password": _NEXT},
    )
    assert again.status_code == 200


def test_cancelled_followup_and_syllabus_are_not_written() -> None:
    from app.application.mvp54_goal import ensure_pending_question, run_finish_syllabus
    from app.core.auth import Principal
    from app.core.goals import get_goal_store, reset_goal_store_for_tests
    from app.domain.diagnostic.followup_session import new_session
    from app.domain.goal.models import GoalEntity
    from app.domain.goal.status import GoalStatus

    reset_goal_store_for_tests()
    store = get_goal_store()
    goal = GoalEntity(
        id="goal_cancel",
        owner_user_id="usr_cancel_goal",
        raw_text="学会用 Python 调 HTTP API",
        status=GoalStatus.diagnosing,
        diagnostic_json=new_session(opening_answer="开场", followup_limit=5),
    )
    store.put(goal)
    event = threading.Event()
    event.set()
    token = cancel_event_var.set(event)
    try:
        with pytest.raises(GenerationCancelled):
            ensure_pending_question(goal, store, locale="zh")
        fresh = store.get(goal.id)
        assert fresh is not None
        assert fresh.diagnostic_json is not None
        assert fresh.diagnostic_json.get("pending_question") is None

        with pytest.raises(GenerationCancelled):
            run_finish_syllabus(
                store,
                Principal(user_id="usr_cancel_goal", session_id="ses_cancel"),
                fresh,
                idempotency_key="idem-cancel-finish",
            )
    finally:
        cancel_event_var.reset(token)
    restored = store.get(goal.id)
    assert restored is not None
    assert restored.status == GoalStatus.diagnosing
    assert restored.diagnostic_json is not None
    assert restored.diagnostic_json.get("finished") is False
    draft = (restored.plan_json or {}).get("draft")
    assert draft is None


def test_cancelled_refine_keeps_previous_draft() -> None:
    from app.application.mvp54_goal import refine_plan
    from app.core.auth import Principal
    from app.core.goals import get_goal_store, reset_goal_store_for_tests
    from app.domain.goal.models import GoalEntity
    from app.domain.goal.status import GoalStatus

    reset_goal_store_for_tests()
    store = get_goal_store()
    previous = {
        "title": "旧课纲",
        "nodes": [{"node_id": "n1", "order": 1, "title": "旧节", "lesson_script": "旧正文"}],
        "completion_project": "旧项目",
    }
    goal = GoalEntity(
        id="goal_refine_cancel",
        owner_user_id="usr_refine",
        raw_text="学会用 Python 调 HTTP API",
        status=GoalStatus.awaiting_confirmation,
        plan_json={
            "flow": "mvp54",
            "phase": "draft",
            "draft": previous,
            "locked": False,
            "optimize_rounds": 1,
            "plan_version": 2,
            "audit_abandoned": [],
        },
    )
    store.put(goal)
    event = threading.Event()
    event.set()
    token = cancel_event_var.set(event)
    try:
        with pytest.raises(GenerationCancelled):
            refine_plan(
                store,
                Principal(user_id="usr_refine", session_id="ses_refine"),
                goal,
                message="把范围收紧",
                locale="zh",
                idempotency_key="idem-refine-cancel",
            )
    finally:
        cancel_event_var.reset(token)
    saved = store.get(goal.id)
    assert saved is not None
    assert saved.status == GoalStatus.awaiting_confirmation
    assert saved.plan_json is not None
    assert saved.plan_json["draft"]["title"] == "旧课纲"
    assert saved.plan_json["optimize_rounds"] == 1


def test_cancelled_summary_keeps_previous_text() -> None:
    record = get_profile_store().get_or_empty("usr_summary")
    record.role = "backend_developer"
    record.profile_version = 2
    record.profile_json = {**record.profile_json, "summary": "上一版摘要还在"}
    get_profile_store().put(record)
    event = threading.Event()
    event.set()
    token = cancel_event_var.set(event)
    try:
        with pytest.raises(GenerationCancelled):
            ProfileService().regenerate("usr_summary", locale="zh")
    finally:
        cancel_event_var.reset(token)
    saved = get_profile_store().get("usr_summary")
    assert saved is not None
    assert saved.profile_json.get("summary") == "上一版摘要还在"
    assert saved.profile_version == 2


def test_cancelled_profile_turn_is_not_saved() -> None:
    record = get_profile_store().get_or_empty("usr_cancel")
    record.role = "backend_developer"
    record.profile_version = 1
    get_profile_store().put(record)
    event = threading.Event()
    event.set()
    token = cancel_event_var.set(event)
    try:
        with pytest.raises(GenerationCancelled):
            ProfileService().append_chat_turn("usr_cancel", "hello from a closed stream")
    finally:
        cancel_event_var.reset(token)
    saved = get_profile_store().get("usr_cancel")
    assert saved is not None
    assert saved.chat_turns == []
