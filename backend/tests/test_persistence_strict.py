"""Session store strictness and health ready probes (MVP-5.1 T-BE-3/4)."""

from __future__ import annotations

import os
from collections.abc import Iterator
from unittest.mock import MagicMock, patch

import pytest
from fastapi.testclient import TestClient

from app.core.config import get_settings
from app.core.session import (
    MemorySessionStore,
    UnavailableSessionStore,
    get_session_store_backend,
    init_session_store,
    reset_session_store_for_tests,
)
from app.core.users import reset_user_store_for_tests
from app.main import create_app


@pytest.fixture()
def _env_clean() -> Iterator[None]:
    get_settings.cache_clear()
    os.environ["APP_ENV"] = "development"
    os.environ["PERSISTENCE_STRICT"] = "false"
    os.environ["SANDBOX_BACKEND"] = "e2b"
    os.environ["E2B_API_KEY"] = "test-startup-only"
    os.environ.pop("REDIS_URL", None)
    os.environ.pop("DATABASE_URL", None)
    get_settings.cache_clear()
    reset_session_store_for_tests(MemorySessionStore())
    reset_user_store_for_tests()
    yield
    get_settings.cache_clear()
    reset_session_store_for_tests(MemorySessionStore())
    reset_user_store_for_tests()


def test_strict_no_redis_url_is_unavailable(_env_clean: None) -> None:
    store = init_session_store(redis_url=None, persistence_strict=True)
    assert isinstance(store, UnavailableSessionStore)
    assert get_session_store_backend() == "unavailable"


def test_strict_redis_url_set_but_unreachable_no_memory_fallback(
    _env_clean: None,
) -> None:
    with patch("redis.Redis.from_url") as from_url:
        client = MagicMock()
        client.ping.side_effect = ConnectionError("refused")
        from_url.return_value = client
        store = init_session_store(
            redis_url="redis://127.0.0.1:6399/0",
            persistence_strict=True,
        )
    assert isinstance(store, UnavailableSessionStore)
    assert get_session_store_backend() == "unavailable"


def test_non_strict_redis_unreachable_falls_back_to_memory(_env_clean: None) -> None:
    with patch("redis.Redis.from_url") as from_url:
        client = MagicMock()
        client.ping.side_effect = ConnectionError("refused")
        from_url.return_value = client
        store = init_session_store(
            redis_url="redis://127.0.0.1:6399/0",
            persistence_strict=False,
        )
    assert isinstance(store, MemorySessionStore)
    assert get_session_store_backend() == "memory"


def test_health_ready_skipped_when_non_strict(_env_clean: None) -> None:
    app = create_app()
    with TestClient(app) as client:
        response = client.get("/api/v2/health/ready")
    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "ok"
    assert body["checks"]["config"] == "ok"
    assert body["checks"]["database"] == "skipped"
    assert body["checks"]["redis"] == "skipped"
    assert body["checks"]["session_backend"] == "memory"


def test_health_ready_fails_when_strict_without_deps(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    get_settings.cache_clear()
    monkeypatch.setenv("APP_ENV", "local")
    monkeypatch.setenv("SANDBOX_BACKEND", "e2b")
    monkeypatch.setenv("E2B_API_KEY", "test-startup-only")
    monkeypatch.setenv("PERSISTENCE_STRICT", "true")
    monkeypatch.delenv("REDIS_URL", raising=False)
    monkeypatch.delenv("DATABASE_URL", raising=False)
    get_settings.cache_clear()
    reset_session_store_for_tests()
    reset_user_store_for_tests()
    app = create_app()
    with TestClient(app) as client:
        response = client.get("/api/v2/health/ready")
    assert response.status_code == 503
    body = response.json()
    assert body["status"] == "not_ready"
    assert body["checks"]["database"] == "fail"
    assert body["checks"]["redis"] == "fail"
    get_settings.cache_clear()
    reset_session_store_for_tests(MemorySessionStore())
