from __future__ import annotations

import json
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

from scripts import check_litellm_gray_evidence

from app.adapters.llm.litellm_transport import LiteLLMTransport
from app.contracts.model_outputs import ProviderCapabilities
from app.core.config import Settings
from app.ports.model_capabilities import CapabilitySnapshot, endpoint_fingerprint


def _settings() -> Settings:
    return Settings(
        app_env="local",
        model_gateway_mode="live",
        service_name="agent_worker",
        model_transport="litellm",
        litellm_local_model_cost_map=True,
        model_provider="openai",
        model_api_key="sk-test-key",
        model_base_url="https://provider.invalid/v1",
        model_name="unit-model",
        model_output_enforcement="json_object",
        database_url="postgresql+psycopg://user:pass@db/learning",
        persistence_strict=True,
        model_prompt_cost_usd_per_1k=0.001,
        model_completion_cost_usd_per_1k=0.002,
    )


def _snapshot(settings: Settings) -> CapabilitySnapshot:
    now = datetime.now(UTC)
    return CapabilitySnapshot(
        provider=settings.model_provider,
        model=settings.model_name_for_role("profile_chat"),
        endpoint_fingerprint=endpoint_fingerprint(settings.model_base_url or ""),
        transport="litellm",
        litellm_version=LiteLLMTransport.litellm_version,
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


def test_evidence_check_fails_closed_for_missing_inputs(
    tmp_path: Path,
    capsys: Any,
) -> None:
    result = check_litellm_gray_evidence.main(
        [
            str(tmp_path / "missing-capability.json"),
            "--evidence-dir",
            str(tmp_path / "missing-dependencies"),
        ]
    )

    assert result == 1
    output = capsys.readouterr().out
    payload = json.loads(output)
    assert payload["ready"] is False
    assert "sk-test" not in output


def test_evidence_check_combines_readiness_and_dependency_gate(
    tmp_path: Path,
    monkeypatch: Any,
    capsys: Any,
) -> None:
    settings = _settings()
    snapshot_path = tmp_path / "capability.json"
    snapshot_path.write_text(json.dumps(_snapshot(settings).to_dict()), encoding="utf-8")
    monkeypatch.setattr(check_litellm_gray_evidence, "get_settings", lambda: settings)
    monkeypatch.setattr(
        check_litellm_gray_evidence,
        "_dependency_result",
        lambda _: {"ready": True, "checks": []},
    )

    result = check_litellm_gray_evidence.main(
        [str(snapshot_path), "--evidence-dir", str(tmp_path / "dependencies")]
    )

    assert result == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["ready"] is True
    assert payload["evidence_schema_version"] == "litellm-gray-evidence-v1"
    fingerprint = payload["configuration"]["config_fingerprint"]
    assert isinstance(fingerprint, str)
    assert fingerprint.startswith("sha256:")
    assert "sk-test-key" not in json.dumps(payload)


def test_evidence_check_includes_observability_gate(
    tmp_path: Path,
    monkeypatch: Any,
    capsys: Any,
) -> None:
    settings = _settings()
    snapshot_path = tmp_path / "capability.json"
    snapshot_path.write_text(json.dumps(_snapshot(settings).to_dict()), encoding="utf-8")
    metrics_path = tmp_path / "metrics.prom"
    metrics_path.write_text(
        "\n".join(
            [
                '# TYPE llm_attempts_total counter',
                'llm_attempts_total{transport="litellm",terminal_status="completed"} 1',
                '# TYPE llm_request_duration_seconds histogram',
                'llm_request_duration_seconds_bucket{transport="litellm",le="1"} 1',
                'llm_request_duration_seconds_bucket{transport="litellm",le="+Inf"} 1',
                'llm_request_duration_seconds_count{transport="litellm"} 1',
            ]
        ),
        encoding="utf-8",
    )
    monkeypatch.setattr(check_litellm_gray_evidence, "get_settings", lambda: settings)
    monkeypatch.setattr(
        check_litellm_gray_evidence,
        "_dependency_result",
        lambda _: {"ready": True, "checks": []},
    )

    result = check_litellm_gray_evidence.main(
        [
            str(snapshot_path),
            "--evidence-dir",
            str(tmp_path / "dependencies"),
            "--metrics-file",
            str(metrics_path),
        ]
    )

    assert result == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["ready"] is True
    assert payload["observability"]["ready"] is True


def test_evidence_check_includes_durable_ledger_gate(
    tmp_path: Path,
    monkeypatch: Any,
    capsys: Any,
) -> None:
    settings = _settings()
    snapshot_path = tmp_path / "capability.json"
    snapshot_path.write_text(json.dumps(_snapshot(settings).to_dict()), encoding="utf-8")
    report_path = tmp_path / "durable.json"
    report_path.write_text(
        json.dumps(
            {
                "evidence_version": "litellm-durable-ledger-v1",
                "ready": True,
                "database": {"status": "ok"},
                "counts": {"capability": 1, "attempt": 2, "budget": 1},
            }
        ),
        encoding="utf-8",
    )
    monkeypatch.setattr(check_litellm_gray_evidence, "get_settings", lambda: settings)
    monkeypatch.setattr(
        check_litellm_gray_evidence,
        "_dependency_result",
        lambda _: {"ready": True, "checks": []},
    )

    result = check_litellm_gray_evidence.main(
        [
            str(snapshot_path),
            "--evidence-dir",
            str(tmp_path / "dependencies"),
            "--durable-ledger-report",
            str(report_path),
        ]
    )

    assert result == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["ready"] is True
    assert payload["durable_ledger"]["counts"] == {
        "capability": 1,
        "attempt": 2,
        "budget": 1,
    }


def test_evidence_check_rejects_incomplete_durable_report(
    tmp_path: Path,
    monkeypatch: Any,
    capsys: Any,
) -> None:
    settings = _settings()
    snapshot_path = tmp_path / "capability.json"
    snapshot_path.write_text(json.dumps(_snapshot(settings).to_dict()), encoding="utf-8")
    report_path = tmp_path / "durable.json"
    report_path.write_text(
        json.dumps(
            {
                "evidence_version": "litellm-durable-ledger-v1",
                "ready": True,
                "database": {"status": "failed"},
                "counts": {"capability": 1, "attempt": 1, "budget": 0},
            }
        ),
        encoding="utf-8",
    )
    monkeypatch.setattr(check_litellm_gray_evidence, "get_settings", lambda: settings)
    monkeypatch.setattr(
        check_litellm_gray_evidence,
        "_dependency_result",
        lambda _: {"ready": True, "checks": []},
    )

    result = check_litellm_gray_evidence.main(
        [
            str(snapshot_path),
            "--evidence-dir",
            str(tmp_path / "dependencies"),
            "--durable-ledger-report",
            str(report_path),
        ]
    )

    assert result == 1
    payload = json.loads(capsys.readouterr().out)
    assert payload["ready"] is False
    assert payload["durable_ledger"]["reason"] == "database_not_ready"
