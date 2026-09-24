"""L1 / K-02 secret matrix startup gates (云舟 IMP-2)."""

from __future__ import annotations

import pytest

from app.core.config import Settings
from app.entrypoints.secret_matrix import (
    SecretMatrixViolation,
    assert_process_secret_matrix,
)


def _settings(**kwargs: object) -> Settings:
    base = {
        "app_env": "local",
        "persistence_strict": False,
        "model_gateway_mode": "fake",
        "sandbox_backend": "mock",
    }
    base.update(kwargs)
    return Settings(**base)  # type: ignore[arg-type]


def test_api_rejects_real_model_key() -> None:
    s = _settings(service_name="api", model_api_key="sk-live-not-a-placeholder")
    with pytest.raises(SecretMatrixViolation, match="MODEL_API_KEY"):
        assert_process_secret_matrix(s, force=True)


def test_api_rejects_real_sandbox_key() -> None:
    s = _settings(service_name="api", e2b_api_key="e2b_live_not_placeholder")
    with pytest.raises(SecretMatrixViolation, match="E2B_API_KEY"):
        assert_process_secret_matrix(s, force=True)


def test_api_allows_empty_or_placeholder_keys() -> None:
    assert_process_secret_matrix(
        _settings(service_name="api", model_api_key=""), force=True
    )
    assert_process_secret_matrix(
        _settings(service_name="api", model_api_key="replace-me-via-secret-store"),
        force=True,
    )
    assert_process_secret_matrix(
        _settings(service_name="api", e2b_api_key=None), force=True
    )


def test_agent_worker_rejects_sandbox_key() -> None:
    s = _settings(
        service_name="agent_worker",
        model_api_key="sk-ok-for-agent",
        e2b_api_key="e2b_should_not_be_here",
    )
    with pytest.raises(SecretMatrixViolation, match="sandbox"):
        assert_process_secret_matrix(s, force=True)


def test_sandbox_worker_rejects_model_key() -> None:
    s = _settings(
        service_name="sandbox_worker",
        model_api_key="sk-should-not-be-here",
        e2b_api_key="e2b_ok_for_sandbox",
    )
    with pytest.raises(SecretMatrixViolation, match="model"):
        assert_process_secret_matrix(s, force=True)


def test_test_env_skips_matrix() -> None:
    s = _settings(
        app_env="test",
        service_name="api",
        model_api_key="sk-would-fail-outside-test",
    )
    assert_process_secret_matrix(s)


def test_settings_skip_flag_honors_dotenv() -> None:
    """``.env`` LA_SKIP_SECRET_MATRIX=1 maps to Settings; must skip without os.environ."""
    s = _settings(
        service_name="api",
        model_api_key="sk-live-not-a-placeholder",
        e2b_api_key="e2b_live_not_placeholder",
        la_skip_secret_matrix=True,
    )
    assert_process_secret_matrix(s)


def test_admit_gate_defaults_open() -> None:
    s = _settings()
    assert s.la_admit_new_v2_thread is True
    assert s.la_admit_new_execution_commands is True


def test_admit_gate_env_override(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("LA_ADMIT_NEW_V2_THREAD", "false")
    monkeypatch.setenv("LA_ADMIT_NEW_EXECUTION_COMMANDS", "false")
    from app.core.config import get_settings

    get_settings.cache_clear()
    s = Settings(
        app_env="local",
        persistence_strict=False,
        model_gateway_mode="fake",
        sandbox_backend="mock",
    )
    assert s.la_admit_new_v2_thread is False
    assert s.la_admit_new_execution_commands is False
