from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from scripts import fingerprint_litellm_gray_config

from app.core.config import Settings


def _settings(**overrides: object) -> Settings:
    values: dict[str, object] = {
        "app_env": "local",
        "model_gateway_mode": "live",
        "service_name": "agent_worker",
        "model_transport": "litellm",
        "litellm_local_model_cost_map": True,
        "model_provider": "openai",
        "model_api_key": "sk-secret-value",
        "model_base_url": "https://provider.example/v1",
        "model_name": "unit-model",
        "model_output_enforcement": "json_object",
        "database_url": "postgresql+psycopg://user:password@db/learning",
        "persistence_strict": True,
        "model_prompt_cost_usd_per_1k": 0.001,
        "model_completion_cost_usd_per_1k": 0.002,
    }
    values.update(overrides)
    return Settings(**values)  # type: ignore[arg-type]


def test_fingerprint_excludes_secrets_and_raw_endpoint(monkeypatch: Any) -> None:
    settings = _settings()
    monkeypatch.setattr(
        fingerprint_litellm_gray_config,
        "installed_litellm_version",
        lambda: "1.102.1",
    )

    payload = fingerprint_litellm_gray_config.build_fingerprint_payload(settings)
    rendered = json.dumps(payload)

    assert isinstance(payload["config_fingerprint"], str)
    assert payload["config_fingerprint"].startswith("sha256:")
    assert isinstance(payload["endpoint_fingerprint"], str)
    assert payload["endpoint_fingerprint"].startswith("sha256:")
    assert payload["api_key_configured"] is True
    assert "sk-secret-value" not in rendered
    assert "provider.example" not in rendered
    assert "password" not in rendered


def test_fingerprint_changes_when_model_changes(monkeypatch: Any) -> None:
    monkeypatch.setattr(
        fingerprint_litellm_gray_config,
        "installed_litellm_version",
        lambda: "1.102.1",
    )
    first = fingerprint_litellm_gray_config.build_fingerprint_payload(_settings())
    second = fingerprint_litellm_gray_config.build_fingerprint_payload(
        _settings(model_name="other-model")
    )

    assert first["config_fingerprint"] != second["config_fingerprint"]


def test_fingerprint_can_write_an_evidence_file(
    tmp_path: Path,
    monkeypatch: Any,
    capsys: Any,
) -> None:
    settings = _settings()
    monkeypatch.setattr(fingerprint_litellm_gray_config, "get_settings", lambda: settings)
    monkeypatch.setattr(
        fingerprint_litellm_gray_config,
        "installed_litellm_version",
        lambda: "1.102.1",
    )
    output_path = tmp_path / "config-fingerprint.json"

    assert fingerprint_litellm_gray_config.main(["--output", str(output_path)]) == 0
    assert json.loads(output_path.read_text(encoding="utf-8"))["config_fingerprint"]
    assert json.loads(capsys.readouterr().out)["model"] == "unit-model"
