from __future__ import annotations

from datetime import UTC, datetime, timedelta
from typing import Any

from app.adapters.llm.litellm_transport import LiteLLMTransport
from app.application.litellm_readiness import evaluate_litellm_readiness
from app.contracts.model_outputs import ProviderCapabilities
from app.core.config import Settings
from app.ports.model_capabilities import CapabilitySnapshot, endpoint_fingerprint


def _settings(**changes: Any) -> Settings:
    values: dict[str, Any] = {
        "app_env": "local",
        "model_gateway_mode": "live",
        "model_transport": "litellm",
        "model_provider": "openai",
        "model_base_url": "https://provider.invalid/v1",
        "model_api_key": "test-key",
        "model_name": "deepseek-flash",
        "model_output_enforcement": "json_object",
        "service_name": "agent_worker",
        "persistence_strict": True,
        "database_url": "postgresql://staging.invalid/learning_agent",
        "model_prompt_cost_usd_per_1k": 0.1,
        "model_completion_cost_usd_per_1k": 0.2,
    }
    values.update(changes)
    return Settings(**values)


def _snapshot(settings: Settings, **changes: Any) -> CapabilitySnapshot:
    now = datetime(2026, 9, 24, tzinfo=UTC)
    values: dict[str, Any] = {
        "provider": settings.model_provider,
        "model": settings.model_name_for_role("profile_chat"),
        "endpoint_fingerprint": endpoint_fingerprint(settings.model_base_url or ""),
        "transport": "litellm",
        "litellm_version": LiteLLMTransport.litellm_version,
        "capabilities": ProviderCapabilities(
            provider=settings.model_provider,
            model=settings.model_name or "",
            json_object=True,
        ),
        "probed_at": now,
        "evidence_version": "probe-v1",
        "expires_at": now + timedelta(days=1),
    }
    values.update(changes)
    return CapabilitySnapshot(**values)


def test_readiness_passes_matching_live_configuration() -> None:
    checks = evaluate_litellm_readiness(
        _settings(),
        _snapshot(_settings()),
        now=datetime(2026, 9, 24, 12, tzinfo=UTC),
    )

    assert all(check.status == "passed" for check in checks)


def test_readiness_fails_closed_for_bad_snapshot() -> None:
    settings = _settings()
    checks = evaluate_litellm_readiness(
        settings,
        _snapshot(settings, probe_status="failed"),
        now=datetime(2026, 9, 24, 12, tzinfo=UTC),
    )

    failed_names = {check.name for check in checks if check.status == "failed"}
    assert "capability_probe_status" in failed_names


def test_readiness_fails_closed_when_litellm_cost_map_is_remote() -> None:
    settings = _settings(litellm_local_model_cost_map=False)
    checks = evaluate_litellm_readiness(settings, _snapshot(settings))

    failed_names = {check.name for check in checks if check.status == "failed"}
    assert "local_cost_map" in failed_names


def test_readiness_fails_closed_outside_worker_or_without_strict_persistence() -> None:
    settings = _settings(service_name="api", persistence_strict=False)
    checks = evaluate_litellm_readiness(settings, _snapshot(settings))

    failed_names = {check.name for check in checks if check.status == "failed"}
    assert {"process_boundary", "persistence_strict"} <= failed_names


def test_readiness_does_not_accept_expired_or_mismatched_snapshot() -> None:
    settings = _settings()
    snapshot = _snapshot(
        settings,
        expires_at=datetime(2026, 9, 24, 11, tzinfo=UTC),
        litellm_version="unknown",
    )

    checks = evaluate_litellm_readiness(
        settings,
        snapshot,
        now=datetime(2026, 9, 24, 12, tzinfo=UTC),
    )

    failed_names = {check.name for check in checks if check.status == "failed"}
    assert {"capability_freshness", "capability_identity"} <= failed_names


def test_readiness_allows_native_litellm_provider_without_custom_base_url() -> None:
    settings = _settings(model_provider="anthropic", model_base_url=None)
    snapshot = _snapshot(
        settings,
        endpoint_fingerprint=endpoint_fingerprint(""),
    )

    checks = evaluate_litellm_readiness(
        settings,
        snapshot,
        now=datetime(2026, 9, 24, 12, tzinfo=UTC),
    )

    assert all(check.status == "passed" for check in checks)


def test_readiness_rejects_configured_enforcement_missing_from_snapshot() -> None:
    settings = _settings(model_output_enforcement="strict")
    snapshot = _snapshot(settings)

    checks = evaluate_litellm_readiness(
        settings,
        snapshot,
        now=datetime(2026, 9, 24, 12, tzinfo=UTC),
    )

    failed_names = {check.name for check in checks if check.status == "failed"}
    assert "capability_output_enforcement" in failed_names
