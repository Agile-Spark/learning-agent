from __future__ import annotations

import json
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

from scripts import import_model_capability_snapshot

from app.adapters.db.llm_ledger import SqlAlchemyCapabilitySnapshotStore
from app.contracts.model_outputs import ProviderCapabilities
from app.ports.model_capabilities import CapabilitySnapshot, endpoint_fingerprint


def _snapshot(
    *, probe_status: str = "accepted", probe_attempts: int = 1, probe_consistent: bool = True
) -> dict[str, Any]:
    now = datetime.now(UTC)
    return CapabilitySnapshot(
        provider="openai",
        model="deepseek-flash",
        endpoint_fingerprint=endpoint_fingerprint("https://provider.invalid/v1"),
        transport="litellm",
        litellm_version="1.102.1",
        capabilities=ProviderCapabilities(json_object=True),
        probed_at=now,
        evidence_version="probe-v1",
        expires_at=now + timedelta(hours=1),
        probe_status=probe_status,  # type: ignore[arg-type]
        probe_attempts=probe_attempts,
        probe_consistent=probe_consistent,
    ).to_dict()


def test_import_rejects_failed_probe_before_database_write(
    tmp_path: Path,
    monkeypatch: Any,
) -> None:
    snapshot_path = tmp_path / "failed.json"
    snapshot_path.write_text(
        json.dumps({"snapshot": _snapshot(probe_status="failed")}),
        encoding="utf-8",
    )
    writes: list[str] = []
    monkeypatch.setattr(
        import_model_capability_snapshot,
        "init_engine",
        lambda _: writes.append("init"),
    )

    result = import_model_capability_snapshot.main(
        [str(snapshot_path), "--database-url", "sqlite:///:memory:"]
    )

    assert result == 2
    assert writes == []


def test_import_accepts_accepted_probe_and_writes_snapshot(
    tmp_path: Path,
    monkeypatch: Any,
    capsys: Any,
) -> None:
    snapshot_path = tmp_path / "accepted.json"
    snapshot_path.write_text(json.dumps({"snapshot": _snapshot()}), encoding="utf-8")
    writes: list[CapabilitySnapshot] = []
    monkeypatch.setattr(import_model_capability_snapshot, "init_engine", lambda _: None)
    monkeypatch.setattr(
        SqlAlchemyCapabilitySnapshotStore,
        "put",
        lambda _, snapshot: writes.append(snapshot),
    )

    result = import_model_capability_snapshot.main(
        [str(snapshot_path), "--database-url", "sqlite:///:memory:"]
    )

    assert result == 0
    assert len(writes) == 1
    assert writes[0].probe_attempts == 1
    assert writes[0].probe_consistent is True
    assert json.loads(capsys.readouterr().out)["status"] == "imported"


def test_import_rejects_inconsistent_probe_evidence(
    tmp_path: Path,
    monkeypatch: Any,
) -> None:
    snapshot_path = tmp_path / "unstable.json"
    snapshot_path.write_text(
        json.dumps({"snapshot": _snapshot(probe_attempts=2, probe_consistent=False)}),
        encoding="utf-8",
    )
    writes: list[CapabilitySnapshot] = []
    monkeypatch.setattr(import_model_capability_snapshot, "init_engine", lambda _: None)
    monkeypatch.setattr(
        SqlAlchemyCapabilitySnapshotStore,
        "put",
        lambda _, snapshot: writes.append(snapshot),
    )

    result = import_model_capability_snapshot.main(
        [str(snapshot_path), "--database-url", "sqlite:///:memory:"]
    )

    assert result == 2
    assert writes == []
