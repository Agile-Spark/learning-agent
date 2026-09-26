from __future__ import annotations

import json
from typing import Any

import httpx
import litellm
import pytest

from app.adapters.llm.litellm_transport import LiteLLMTransport, installed_litellm_version
from app.contracts.model_outputs import (
    DiagnosticFollowupV1,
    ModelOutputInvalid,
    default_registry,
    default_runtime,
)
from app.ports.model_gateway import TokenUsage
from app.ports.model_transport import (
    DispatchState,
    ProviderRequest,
    ProviderTransportError,
)


def _request(**changes: Any) -> ProviderRequest:
    values: dict[str, Any] = {
        "model": "deepseek/deepseek-chat",
        "messages": [{"role": "user", "content": "return JSON"}],
        "response_format": {"type": "json_object"},
        "timeout_ms": 2_000,
        "max_output_tokens": 128,
        "api_key": "test-key",
        "api_base": "https://provider.invalid/v1",
        "attempt_id": "attempt-test-1",
    }
    values.update(changes)
    return ProviderRequest(**values)


def test_transport_reports_installed_litellm_distribution_version() -> None:
    assert LiteLLMTransport.litellm_version == installed_litellm_version()
    assert LiteLLMTransport.litellm_version != "unknown"


def test_complete_maps_response_and_disables_litellm_retry() -> None:
    seen: dict[str, Any] = {}

    def completion(**kwargs: Any) -> dict[str, Any]:
        seen.update(kwargs)
        return {
            "id": "provider-request-1",
            "choices": [
                {
                    "finish_reason": "stop",
                    "message": {"content": json.dumps({"ok": True})},
                }
            ],
            "usage": {"prompt_tokens": 3, "completion_tokens": 4},
        }

    response = LiteLLMTransport(completion=completion).complete(_request())

    assert response.content == '{"ok": true}'
    assert response.finish_reason == "stop"
    assert response.attempt.attempt_id == "attempt-test-1"
    assert response.attempt.dispatch_state == DispatchState.COMPLETED
    assert response.attempt.provider_request_id == "provider-request-1"
    assert response.attempt.usage == TokenUsage(3, 4, 7)
    assert seen["response_format"] == {"type": "json_object"}
    assert seen["num_retries"] == 0
    assert seen["timeout"] == 2
    assert seen["max_tokens"] == 128
    assert seen["stream"] is False


def test_complete_passes_explicit_non_openai_provider() -> None:
    seen: dict[str, Any] = {}

    def completion(**kwargs: Any) -> dict[str, Any]:
        seen.update(kwargs)
        return {"choices": [{"message": {"content": "{}"}}]}

    LiteLLMTransport(completion=completion).complete(
        _request(provider="anthropic")
    )

    assert seen["custom_llm_provider"] == "anthropic"


def test_complete_disables_deepseek_thinking_for_structured_output() -> None:
    seen: dict[str, Any] = {}

    def completion(**kwargs: Any) -> dict[str, Any]:
        seen.update(kwargs)
        return {"choices": [{"message": {"content": "{}"}}]}

    LiteLLMTransport(completion=completion).complete(
        _request(provider="openai", api_base="https://api.deepseek.com")
    )

    assert seen["temperature"] == 0.2
    assert seen["extra_body"] == {"thinking": {"type": "disabled"}}


def test_complete_exercises_litellm_http_boundary(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    seen: dict[str, Any] = {}

    def handler(request: httpx.Request) -> httpx.Response:
        seen["url"] = str(request.url)
        seen["body"] = json.loads(request.content)
        return httpx.Response(
            200,
            json={
                "id": "provider-request-mock",
                "choices": [
                    {
                        "finish_reason": "stop",
                        "message": {"content": "{}"},
                    }
                ],
                "usage": {
                    "prompt_tokens": 2,
                    "completion_tokens": 3,
                    "total_tokens": 5,
                },
            },
        )

    client = httpx.Client(transport=httpx.MockTransport(handler))
    monkeypatch.setattr(litellm, "client_session", client)
    try:
        response = LiteLLMTransport().complete(
            _request(provider="openai")
        )
    finally:
        client.close()

    assert seen["url"] == "https://provider.invalid/v1/chat/completions"
    assert seen["body"]["model"] == "deepseek/deepseek-chat"
    assert seen["body"]["response_format"] == {"type": "json_object"}
    assert response.attempt.provider_request_id == "provider-request-mock"
    assert response.attempt.usage == TokenUsage(2, 3, 5)


def test_deepseek_options_reach_litellm_http_boundary(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    seen: dict[str, Any] = {}

    def handler(request: httpx.Request) -> httpx.Response:
        seen["body"] = json.loads(request.content)
        return httpx.Response(
            200,
            json={
                "id": "provider-request-deepseek-mock",
                "choices": [{"message": {"content": "{}"}}],
            },
        )

    client = httpx.Client(transport=httpx.MockTransport(handler))
    monkeypatch.setattr(litellm, "client_session", client)
    try:
        LiteLLMTransport().complete(
            _request(
                provider="openai",
                api_base="https://api.deepseek.com",
            )
        )
    finally:
        client.close()

    assert seen["body"]["temperature"] == 0.2
    assert seen["body"]["thinking"] == {"type": "disabled"}


@pytest.mark.parametrize(
    "response_format",
    [
        {"type": "json_schema", "json_schema": {"name": "Demo", "strict": True}},
        {"type": "json_object"},
    ],
)
def test_complete_passes_structured_response_format(response_format: dict[str, Any]) -> None:
    seen: dict[str, Any] = {}

    def completion(**kwargs: Any) -> dict[str, Any]:
        seen.update(kwargs)
        return {"choices": [{"message": {"content": "{}"}}]}

    LiteLLMTransport(completion=completion).complete(
        _request(response_format=response_format)
    )
    assert seen["response_format"] == response_format


@pytest.mark.parametrize(
    "error,code,status",
    [
        (TimeoutError("provider timeout"), "UPSTREAM_TIMEOUT", "timeout"),
        (ValueError("provider rejected"), "UPSTREAM_MODEL_ERROR", "provider_error"),
    ],
)
def test_provider_errors_are_unknown_and_never_auto_fallback(
    error: Exception, code: str, status: str
) -> None:
    calls = 0

    def completion(**_: Any) -> None:
        nonlocal calls
        calls += 1
        raise error

    with pytest.raises(ProviderTransportError) as exc_info:
        LiteLLMTransport(completion=completion).complete(_request())

    failure = exc_info.value
    assert calls == 1
    assert failure.code == code
    assert failure.attempt.dispatch_state == DispatchState.UNKNOWN
    assert failure.attempt.terminal_status == status
    assert failure.attempt.provider_request_id is None


def test_provider_bad_request_maps_to_safe_400_error_code() -> None:
    class BadRequestError(Exception):
        pass

    def completion(**_: Any) -> None:
        raise BadRequestError("provider rejected response_format")

    with pytest.raises(ProviderTransportError) as exc_info:
        LiteLLMTransport(completion=completion).complete(_request())

    assert exc_info.value.code == "UPSTREAM_BAD_REQUEST"
    assert exc_info.value.attempt.dispatch_state == DispatchState.UNKNOWN


def test_missing_usage_is_not_fabricated() -> None:
    response = LiteLLMTransport(
        completion=lambda **_: {"id": "request-2", "choices": [{"message": {"content": "{}"}}]}
    ).complete(_request())
    assert response.attempt.usage is None


def test_transport_content_uses_shared_contract_runtime_for_validation() -> None:
    response = LiteLLMTransport(
        completion=lambda **_: {
            "id": "request-contract",
            "choices": [
                {
                    "finish_reason": "stop",
                    "message": {
                        "content": '{"schema_version":"DiagnosticFollowupV1",'
                        '"question":"请举一个具体例子？"}'
                    },
                }
            ],
        }
    ).complete(_request(response_format={"type": "json_object"}))
    definition = default_registry.resolve("DiagnosticFollowup", "1")
    validated = default_runtime.decode_and_validate(
        definition,
        response.content,
        finish_reason=response.finish_reason,
        provider_request_id=response.attempt.provider_request_id,
    )
    assert isinstance(validated.value, DiagnosticFollowupV1)
    assert validated.value.question == "请举一个具体例子？"

    with pytest.raises(ModelOutputInvalid):
        default_runtime.decode_and_validate(definition, "not-json secret-user-content")


def test_invalid_provider_response_is_unknown_without_logging_content() -> None:
    with pytest.raises(ProviderTransportError) as exc_info:
        LiteLLMTransport(
            completion=lambda **_: {
                "id": "request-3",
            }
        ).complete(_request())

    assert exc_info.value.code == "PROVIDER_RESPONSE_INVALID"
    assert exc_info.value.attempt.dispatch_state == DispatchState.UNKNOWN
    assert exc_info.value.attempt.provider_request_id == "request-3"
