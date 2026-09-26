from __future__ import annotations

import pytest

from app.adapters.llm.factory import (
    build_model_gateway,
    clear_model_gateway_cache,
    get_model_gateway,
    reset_model_gateway_for_tests,
)
from app.adapters.llm.fake_model import FakeModelGateway
from app.adapters.llm.transport_gateway import TransportModelGateway
from app.core.config import Settings, get_settings
from app.core.errors import AppError


def test_live_factory_builds_litellm_transport_for_worker() -> None:
    gateway = build_model_gateway(
        Settings(
            app_env="local",
            model_gateway_mode="live",
            service_name="agent_worker",
            model_api_key="sk-test-not-a-real-key-for-unit",
            model_base_url="https://api.example.invalid/v1",
            model_name="unit-model",
        )
    )

    assert isinstance(gateway, TransportModelGateway)


def test_live_factory_rejects_non_worker_process() -> None:
    with pytest.raises(AppError) as exc_info:
        build_model_gateway(
            Settings(
                app_env="local",
                model_gateway_mode="live",
                service_name="api",
                model_api_key="sk-test-not-a-real-key-for-unit",
                model_base_url="https://api.example.invalid/v1",
                model_name="unit-model",
            )
        )

    assert exc_info.value.code == "MODEL_GRAY_DISABLED"


def test_live_factory_allows_explicit_local_direct_access() -> None:
    gateway = build_model_gateway(
        Settings(
            app_env="local",
            model_gateway_mode="live",
            service_name="api",
            local_direct_model_access=True,
            model_api_key="sk-test-not-a-real-key-for-unit",
            model_base_url="https://api.example.invalid/v1",
            model_name="unit-model",
        )
    )

    assert isinstance(gateway, TransportModelGateway)


def test_factory_never_silently_downgrades_live_to_fake() -> None:
    settings = Settings(
        app_env="local",
        model_gateway_mode="live",
        service_name="agent_worker",
        model_api_key=None,
        model_base_url=None,
        model_name=None,
    )
    gateway = build_model_gateway(settings=settings)

    assert isinstance(gateway, TransportModelGateway)
    assert not isinstance(gateway, FakeModelGateway)


def test_fake_mode_gateway_is_fake(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("MODEL_GATEWAY_MODE", "fake")
    get_settings.cache_clear()
    clear_model_gateway_cache()

    assert isinstance(get_model_gateway(), FakeModelGateway)

    reset_model_gateway_for_tests(FakeModelGateway())
    clear_model_gateway_cache()
