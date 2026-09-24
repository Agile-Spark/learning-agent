"""IMP-10a／10d · LA_DRILL_REDIS_FAULT 进程内接线（云舟开关语义＋轻量挂接）。

负向断言注释：禁止用 ``docker compose stop redis``／整 Redis 不可达
冒充 F2a（N）。整停＝N+S → 仅可记 F2b／S，禁勾 AC-M6-N。
"""

from __future__ import annotations

from collections.abc import Iterator

import pytest
from pydantic import ValidationError

from app.adapters.redis.notify import (
    publish_classroom_wake,
    reset_redis_notify_for_tests,
)
from app.core.config import Settings, get_settings
from app.core.redis_fault import (
    get_effective_redis_fault_mode,
    is_notify_fault_active,
    is_session_fault_active,
    reset_redis_fault_for_tests,
    resolve_effective_mode,
    set_redis_fault_mode_for_tests,
)
from app.core.session import (
    MemorySessionStore,
    SessionRecord,
    SessionStoreUnavailableError,
    check_redis,
    reset_session_store_for_tests,
)


@pytest.fixture(autouse=True)
def _reset_drill() -> Iterator[None]:
    reset_redis_fault_for_tests()
    reset_redis_notify_for_tests()
    reset_session_store_for_tests(MemorySessionStore())
    get_settings.cache_clear()
    yield
    reset_redis_fault_for_tests()
    get_settings.cache_clear()


def _settings(**kwargs: object) -> Settings:
    defaults: dict[str, object] = {
        "app_env": "test",
        "persistence_strict": False,
        "model_gateway_mode": "fake",
        "sandbox_backend": "mock",
        "la_drill_redis_fault": "off",
    }
    defaults.update(kwargs)
    get_settings.cache_clear()
    return Settings(**defaults)  # type: ignore[arg-type]


def test_drill_defaults_off() -> None:
    s = _settings()
    assert s.la_drill_redis_fault == "off"
    assert s.effective_drill_redis_fault == "off"
    assert get_effective_redis_fault_mode(s) == "off"


def test_notify_arms_in_test_env() -> None:
    s = _settings(la_drill_redis_fault="notify")
    assert s.effective_drill_redis_fault == "notify"
    assert is_notify_fault_active(s) is True
    assert is_session_fault_active(s) is False


def test_session_arms_in_local_env() -> None:
    s = _settings(app_env="local", la_drill_redis_fault="session")
    assert s.effective_drill_redis_fault == "session"
    assert is_session_fault_active(s) is True


def test_production_refuses_non_off() -> None:
    with pytest.raises(ValidationError, match="LA_DRILL_REDIS_FAULT"):
        _settings(
            app_env="production",
            model_gateway_mode="live",
            la_drill_redis_fault="notify",
        )
    with pytest.raises(ValidationError, match="LA_DRILL_REDIS_FAULT"):
        _settings(
            app_env="prod",
            model_gateway_mode="live",
            la_drill_redis_fault="session",
        )


def test_staging_ignores_non_off() -> None:
    s = _settings(app_env="staging", la_drill_redis_fault="notify")
    assert s.la_drill_redis_fault == "off"
    assert get_effective_redis_fault_mode(s) == "off"


def test_invalid_mode_raises() -> None:
    with pytest.raises(ValidationError, match="LA_DRILL_REDIS_FAULT"):
        _settings(la_drill_redis_fault="redis_down")


def test_notify_fault_does_not_break_session_probe() -> None:
    """F2a：notify 故障不毁 session／ready 的 redis(S) 探针。

    负向：本测用进程内开关，**不是**停整 Redis 容器。
    """
    set_redis_fault_mode_for_tests("notify")
    assert check_redis(redis_url=None) == "skipped"
    store = MemorySessionStore()
    store.put(
        SessionRecord(
            session_id="s1",
            user_id="u1",
            created_at=0.0,
            expires_at=9_999_999_999.0,
            revoked=False,
            csrf_secret="x",
        )
    )
    assert store.get("s1") is not None
    assert publish_classroom_wake("cth_1") is False


def test_session_fault_fail_closed() -> None:
    """F2b：session 故障 fail-closed；ready redis 探针 fail。"""
    set_redis_fault_mode_for_tests("session")
    assert check_redis(redis_url=None) == "fail"
    store = MemorySessionStore()
    with pytest.raises(SessionStoreUnavailableError):
        store.get("any")
    # notify 通道本身仍可 publish（S 与 N 分离）
    assert publish_classroom_wake("cth_2") is True


def test_resolve_effective_local_like_matrix() -> None:
    assert resolve_effective_mode(configured="notify", app_env="development") == "notify"
    assert resolve_effective_mode(configured="session", app_env="dev") == "session"
    assert resolve_effective_mode(configured="notify", app_env="staging") == "off"


def test_f2a_ready_ok_with_notify_degraded_and_journal_backfill() -> None:
    """IMP-10b：N 域 → ready 仍 ok；journal 补读；标签 N（≠ 停整 Redis）。"""
    from fastapi.testclient import TestClient

    from app.core.metrics import REDIS_FAULT_EVENTS_TOTAL
    from app.main import create_app
    from app.modules.classroom.contracts import AcceptRunCommand, CreateThreadCommand
    from app.modules.classroom.public import reset_classroom_v2_facade

    set_redis_fault_mode_for_tests("notify")
    facade = reset_classroom_v2_facade()
    thread = facade.create_thread(
        owner_user_id="usr_f2a",
        command=CreateThreadCommand(goal_id="g1", curriculum_version="cv1"),
        thread_id="cth_f2a_bf",
    )
    facade.accept_run(
        owner_user_id="usr_f2a",
        thread_id=thread.thread_id,
        command=AcceptRunCommand(intent="user_turn", input={"text": "hi"}),
        idempotency_key="idem_f2a_bf",
    )
    page = facade.list_journal_page(
        owner_user_id="usr_f2a",
        thread_id=thread.thread_id,
        after_seq=0,
        limit=50,
    )
    assert len(page.events) >= 1
    assert publish_classroom_wake(thread.thread_id) is False

    get_settings.cache_clear()
    with TestClient(create_app()) as client:
        response = client.get("/api/v2/health/ready")
    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "ok"
    assert body["checks"]["redis_notify"] == "degraded"
    assert body["checks"]["redis_session"] != "fail"
    assert body["checks"].get("redis_fault_domain") == "N"
    assert (
        REDIS_FAULT_EVENTS_TOTAL.labels(
            redis_fault_domain="N",
            reason="notify_miss",
        )._value.get()
        >= 1
    )


def test_f2b_ready_not_ready_session_domain() -> None:
    """IMP-10c：S 域 → ready not-ready；受保护路径可读标签 =S。"""
    from fastapi.testclient import TestClient

    from app.main import create_app

    set_redis_fault_mode_for_tests("session")
    get_settings.cache_clear()
    with TestClient(create_app()) as client:
        response = client.get("/api/v2/health/ready")
    assert response.status_code == 503
    body = response.json()
    assert body["status"] == "not_ready"
    assert body["checks"]["redis"] == "fail"
    assert body["checks"]["redis_session"] == "fail"
    assert body["checks"].get("redis_fault_domain") == "S"


def test_drill_off_notify_and_session_uninjected() -> None:
    """IMP-10d：off 无注入 — notify 可 publish；session 可写；ready notify=ok。"""
    from fastapi.testclient import TestClient

    from app.main import create_app

    set_redis_fault_mode_for_tests("off")
    store = MemorySessionStore()
    store.put(
        SessionRecord(
            session_id="s_off",
            user_id="u_off",
            created_at=0.0,
            expires_at=9_999_999_999.0,
            revoked=False,
            csrf_secret="y",
        )
    )
    assert store.get("s_off") is not None
    assert publish_classroom_wake("cth_off") is True

    get_settings.cache_clear()
    with TestClient(create_app()) as client:
        response = client.get("/api/v2/health/ready")
    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "ok"
    assert body["checks"]["redis_notify"] == "ok"
    assert "redis_fault_domain" not in body["checks"]
