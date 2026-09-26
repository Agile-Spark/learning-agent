from __future__ import annotations

from datetime import UTC, datetime, timedelta
from typing import Any

import pytest

from app.contracts.model_outputs import ProviderCapabilities
from app.ports.model_capabilities import (
    CapabilitySnapshot,
    CapabilitySnapshotUnavailable,
    InMemoryCapabilitySnapshotStore,
    endpoint_fingerprint,
)


def _snapshot(**changes: Any) -> CapabilitySnapshot:
    now = datetime(2026, 9, 24, tzinfo=UTC)
    values: dict[str, Any] = {
        "provider": "openai",
        "model": "deepseek-flash",
        "endpoint_fingerprint": endpoint_fingerprint("https://provider.invalid/v1/"),
        "transport": "litellm",
        "litellm_version": "1.102.1",
        "capabilities": ProviderCapabilities(
            provider="openai",
            model="deepseek-flash",
            json_object=True,
        ),
        "probed_at": now,
        "evidence_version": "probe-v1",
        "expires_at": now + timedelta(days=7),
    }
    values.update(changes)
    return CapabilitySnapshot(**values)


def test_endpoint_fingerprint_does_not_store_endpoint_text() -> None:
    fingerprint = endpoint_fingerprint("https://provider.invalid/v1/")

    assert fingerprint.startswith("sha256:")
    assert "provider.invalid" not in fingerprint


def test_snapshot_is_usable_only_with_current_evidence() -> None:
    snapshot = _snapshot()
    now = datetime(2026, 9, 25, tzinfo=UTC)

    assert snapshot.provider_capabilities(now=now, expected_evidence_version="probe-v1").json_object
    with pytest.raises(CapabilitySnapshotUnavailable):
        snapshot.provider_capabilities(now=now, expected_evidence_version="probe-v2")
    with pytest.raises(CapabilitySnapshotUnavailable):
        snapshot.provider_capabilities(
            now=datetime(2026, 10, 2, tzinfo=UTC), expected_evidence_version="probe-v1"
        )


def test_failed_probe_is_fail_closed_and_store_is_keyed() -> None:
    failed = _snapshot(probe_status="failed")
    store = InMemoryCapabilitySnapshotStore()
    store.put(failed)

    assert store.get(failed.key) == failed
    with pytest.raises(CapabilitySnapshotUnavailable):
        failed.provider_capabilities(
            now=datetime(2026, 9, 25, tzinfo=UTC), expected_evidence_version="probe-v1"
        )


def test_snapshot_serialization_contains_evidence_without_endpoint() -> None:
    serialized = _snapshot().to_dict()
    capabilities = serialized["capabilities"]
    assert isinstance(capabilities, dict)

    assert serialized["evidence_version"] == "probe-v1"
    assert "endpoint" not in serialized
    assert capabilities["json_object"] is True
    assert serialized["probe_attempts"] == 1
    assert serialized["probe_consistent"] is True


def test_inconsistent_probe_snapshot_is_not_usable() -> None:
    snapshot = _snapshot(probe_consistent=False, probe_attempts=2)

    with pytest.raises(CapabilitySnapshotUnavailable):
        snapshot.provider_capabilities(
            now=datetime(2026, 9, 25, tzinfo=UTC), expected_evidence_version="probe-v1"
        )
