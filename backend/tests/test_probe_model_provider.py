from __future__ import annotations

from scripts.probe_model_provider import _planned, run_probe

from app.ports.model_capabilities import probe_evidence_status


def test_probe_status_accepts_explicit_provider_capability_rejections() -> None:
    probes: dict[str, dict[str, object]] = {
        "strict_json_schema": {"status": "rejected", "http_status": 400},
        "json_object": {"status": "accepted", "http_status": 200},
        "streaming_structured": {"status": "rejected", "http_status": 400},
    }

    assert probe_evidence_status(probes) == "accepted"


def test_probe_status_fails_closed_for_transport_or_unexpected_http_errors() -> None:
    probes: dict[str, dict[str, object]] = {
        "strict_json_schema": {"status": "transport_error"},
        "json_object": {"status": "accepted", "http_status": 200},
        "streaming_structured": {"status": "error", "http_status": 500},
    }

    assert probe_evidence_status(probes) == "failed"


def test_probe_status_fails_closed_for_empty_evidence() -> None:
    assert probe_evidence_status({}) == "failed"


def test_probe_plan_keeps_provider_identity() -> None:
    planned = _planned("https://provider.invalid/v1", "unit-model", "anthropic")

    assert planned["provider"] == "anthropic"


def test_litellm_probe_passes_provider_and_format_to_completion() -> None:
    seen: list[dict[str, object]] = []

    def completion(**kwargs: object) -> object:
        seen.append(kwargs)
        if kwargs["stream"]:
            return iter([{"choices": [{"delta": {"content": "{}"}}]}])
        return {"choices": []}

    result = run_probe(
        base_url="https://provider.invalid/v1",
        model="unit-model",
        provider="anthropic",
        api_key="test-key",
        timeout=1,
        transport="litellm",
        completion=completion,
    )

    assert len(seen) == 3
    assert all(call["custom_llm_provider"] == "anthropic" for call in seen)
    assert all(call["api_base"] == "https://provider.invalid/v1" for call in seen)
    strict_format = seen[0]["response_format"]
    assert isinstance(strict_format, dict)
    assert strict_format["type"] == "json_schema"
    assert seen[1]["response_format"] == {"type": "json_object"}
    assert seen[2]["stream"] is True
    assert all(call["temperature"] == 0.2 for call in seen)
    assert result["capabilities"] == {
        "strict_json_schema": True,
        "json_object": True,
        "streaming_structured": True,
    }


def test_litellm_probe_disables_deepseek_thinking() -> None:
    seen: list[dict[str, object]] = []

    def completion(**kwargs: object) -> object:
        seen.append(kwargs)
        if kwargs["stream"]:
            return iter([{"choices": [{"delta": {"content": "{}"}}]}])
        return {"choices": []}

    run_probe(
        base_url="https://api.deepseek.com",
        model="deepseek-flash",
        provider="openai",
        api_key="test-key",
        timeout=1,
        transport="litellm",
        completion=completion,
    )

    assert len(seen) == 3
    assert all(
        call["extra_body"] == {"thinking": {"type": "disabled"}} for call in seen
    )


def test_litellm_probe_rejects_provider_status_without_exposing_error_body() -> None:
    class ProviderRejected(Exception):
        status_code = 400

    def completion(**_: object) -> object:
        raise ProviderRejected("provider response contains sensitive body")

    result = run_probe(
        base_url="https://provider.invalid/v1",
        model="unit-model",
        provider="anthropic",
        api_key="test-key",
        timeout=1,
        transport="litellm",
        completion=completion,
    )

    assert result["probes"]["json_object"] == {
        "status": "rejected",
        "http_status": 400,
    }
    assert "sensitive body" not in str(result)


def test_native_litellm_probe_does_not_require_base_url() -> None:
    seen: list[dict[str, object]] = []

    def completion(**kwargs: object) -> object:
        seen.append(kwargs)
        if kwargs["stream"]:
            return iter([{"choices": [{"delta": {"content": "{}"}}]}])
        return {"choices": []}

    result = run_probe(
        base_url="",
        model="unit-model",
        provider="anthropic",
        api_key="test-key",
        timeout=1,
        transport="litellm",
        completion=completion,
    )

    assert result["snapshot"]["endpoint_fingerprint"]
    assert all("api_base" not in call for call in seen)


def test_probe_requires_consistent_results_across_stability_attempts() -> None:
    calls = 0

    class ProviderFailure(Exception):
        status_code = 500

    def completion(**kwargs: object) -> object:
        nonlocal calls
        calls += 1
        if calls > 3:
            raise ProviderFailure("unstable provider")
        if kwargs["stream"]:
            return iter([{"choices": [{"delta": {"content": "{}"}}]}])
        return {"choices": [{"message": {"content": "{}"}}]}

    result = run_probe(
        base_url="https://provider.invalid/v1",
        model="unit-model",
        provider="anthropic",
        api_key="test-key",
        timeout=1,
        transport="litellm",
        stability_attempts=2,
        completion=completion,
    )

    assert calls == 6
    assert result["stability"] == {
        "attempts": 2,
        "consistent": False,
        "accepted_attempts": 1,
        "failed_attempts": 1,
    }
    assert result["snapshot"]["probe_status"] == "failed"
    assert result["snapshot"]["probe_attempts"] == 2
    assert result["snapshot"]["probe_consistent"] is False
