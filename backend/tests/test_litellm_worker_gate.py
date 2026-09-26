from __future__ import annotations

from datetime import UTC, datetime, timedelta
from typing import Any, cast

import pytest

from app.contracts.model_outputs import ProviderCapabilities
from app.core.config import Settings
from app.entrypoints.agent_worker.__main__ import _assert_litellm_ready
from app.ports.model_capabilities import CapabilitySnapshot, endpoint_fingerprint


def _settings(**overrides: object) -> Settings:
    values: dict[str, object] = {
        "app_env": "local",
        "model_gateway_mode": "live",
        "service_name": "agent_worker",
        "model_transport": "litellm",
        "litellm_local_model_cost_map": True,
        "model_provider": "openai",
        "model_api_key": "sk-test-key",
        "model_base_url": "https://provider.invalid/v1",
        "model_name": "unit-model",
        "model_output_enforcement": "json_object",
        "database_url": "postgresql+psycopg://user:pass@db/learning",
        "persistence_strict": True,
        "model_prompt_cost_usd_per_1k": 0.001,
        "model_completion_cost_usd_per_1k": 0.002,
    }
    values.update(overrides)
    return Settings(**cast(Any, values))


def _snapshot(settings: Settings) -> CapabilitySnapshot:
    now = datetime.now(UTC)
    return CapabilitySnapshot(
        provider=settings.model_provider,
        model=settings.model_name_for_role("profile_chat"),
        endpoint_fingerprint=endpoint_fingerprint(settings.model_base_url or ""),
        transport="litellm",
        litellm_version="1.102.1",
        capabilities=ProviderCapabilities(
            provider=settings.model_provider,
            model=settings.model_name_for_role("profile_chat"),
            json_object=True,
        ),
        probed_at=now,
        evidence_version="probe-v1",
        expires_at=now + timedelta(hours=1),
        probe_status="accepted",
    )


def test_worker_gate_fails_closed_without_capability_snapshot() -> None:
    with pytest.raises(RuntimeError, match="capability_snapshot"):
        _assert_litellm_ready(_settings())


def test_worker_gate_hides_capability_store_connection_details(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    def unavailable(_store: object, _key: object) -> None:
        raise RuntimeError("postgres://secret-user:secret-password@db/internal")

    monkeypatch.setattr(
        "app.adapters.db.llm_ledger.SqlAlchemyCapabilitySnapshotStore.get",
        unavailable,
    )

    with pytest.raises(RuntimeError, match="capability store is unavailable") as exc_info:
        _assert_litellm_ready(_settings())
    assert "secret-password" not in str(exc_info.value)


def test_worker_gate_accepts_matching_snapshot(monkeypatch: pytest.MonkeyPatch) -> None:
    settings = _settings()
    snapshot = _snapshot(settings)
    monkeypatch.setattr(
        "app.adapters.db.llm_ledger.SqlAlchemyCapabilitySnapshotStore.get",
        lambda _store, _key: snapshot,
    )
    monkeypatch.setattr(
        "app.adapters.llm.litellm_transport.LiteLLMTransport.litellm_version",
        snapshot.litellm_version,
    )

    _assert_litellm_ready(settings)
