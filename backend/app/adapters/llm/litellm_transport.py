"""Limited synchronous LiteLLM transport for the stage-zero POC."""

from __future__ import annotations

import logging
import os
from collections.abc import Callable, Iterator
from dataclasses import replace
from importlib.metadata import PackageNotFoundError
from importlib.metadata import version as package_version
from typing import Any

os.environ["LITELLM_LOCAL_MODEL_COST_MAP"] = "true"

import litellm

from app.ports.model_gateway import TokenUsage
from app.ports.model_transport import (
    AttemptMeta,
    DispatchState,
    ModelTransport,
    ProviderEvent,
    ProviderRequest,
    ProviderResponse,
    ProviderTransportError,
)

logger = logging.getLogger("learningagent.llm.litellm_transport")

Completion = Callable[..., Any]


def installed_litellm_version() -> str:
    """Return the installed LiteLLM distribution version for audit evidence."""

    try:
        return package_version("litellm")
    except PackageNotFoundError:
        return str(getattr(litellm, "__version__", "unknown"))


class LiteLLMTransport(ModelTransport):
    """Call ``litellm.completion`` once and normalize its response.

    This POC deliberately has no retry, repair, fallback, or streaming logic.
    An exception does not prove that a request was not sent, so failed attempts
    are conservatively marked ``unknown``.
    """

    transport_name = "litellm"
    litellm_version = installed_litellm_version()

    def __init__(
        self,
        *,
        completion: Completion | None = None,
        transport_name: str = "litellm",
    ) -> None:
        self._completion = completion or litellm.completion
        self.transport_name = transport_name

    def complete(self, request: ProviderRequest) -> ProviderResponse:
        attempt = AttemptMeta(
            attempt_id=request.attempt_id,
            transport=self.transport_name,
            model=request.model,
            dispatch_state=DispatchState.DISPATCHING,
        )
        kwargs: dict[str, Any] = {
            "model": request.model,
            "messages": request.messages,
            "stream": False,
            "num_retries": 0,
            "temperature": 0.2,
        }
        if request.response_format is not None:
            kwargs["response_format"] = request.response_format
        if request.timeout_ms is not None:
            kwargs["timeout"] = max(request.timeout_ms, 1) / 1000
        if request.max_output_tokens is not None:
            kwargs["max_tokens"] = request.max_output_tokens
        if request.api_key is not None:
            kwargs["api_key"] = request.api_key
        if request.api_base is not None:
            kwargs["api_base"] = request.api_base
        if _is_deepseek_endpoint(request.api_base):
            kwargs["extra_body"] = {"thinking": {"type": "disabled"}}
        provider = (request.provider or "").strip()
        if provider:
            kwargs["custom_llm_provider"] = provider

        try:
            raw_response = self._completion(**kwargs)
        except Exception as exc:
            failed_attempt = _replace_attempt(
                attempt,
                dispatch_state=DispatchState.UNKNOWN,
                terminal_status=_error_status(exc),
            )
            logger.warning(
                "llm_transport_failed attempt_id=%s model=%s error_code=%s "
                "dispatch_state=%s error_type=%s",
                failed_attempt.attempt_id,
                failed_attempt.model,
                _error_code(exc),
                failed_attempt.dispatch_state,
                type(exc).__name__,
            )
            raise ProviderTransportError(
                "LiteLLM provider request failed",
                attempt=failed_attempt,
                code=_error_code(exc),
            ) from None

        provider_request_id = _provider_request_id(raw_response)
        usage = _map_usage(_read_field(raw_response, "usage"))
        finish_reason = _finish_reason(raw_response)
        try:
            content = _content(raw_response)
        except ValueError:
            failed_attempt = _replace_attempt(
                attempt,
                dispatch_state=DispatchState.UNKNOWN,
                provider_request_id=provider_request_id,
                usage=usage,
                terminal_status="response_parse_error",
            )
            logger.warning(
                "llm_transport_response_invalid attempt_id=%s model=%s "
                "provider_request_id=%s dispatch_state=%s",
                failed_attempt.attempt_id,
                failed_attempt.model,
                failed_attempt.provider_request_id or "-",
                failed_attempt.dispatch_state,
            )
            raise ProviderTransportError(
                "LiteLLM returned an invalid provider response",
                attempt=failed_attempt,
                code="PROVIDER_RESPONSE_INVALID",
            ) from None

        completed_attempt = _replace_attempt(
            attempt,
            dispatch_state=DispatchState.COMPLETED,
            provider_request_id=provider_request_id,
            usage=usage,
            terminal_status="completed",
        )
        logger.info(
            "llm_transport_completed attempt_id=%s model=%s provider_request_id=%s "
            "dispatch_state=%s content_length=%s",
            completed_attempt.attempt_id,
            completed_attempt.model,
            completed_attempt.provider_request_id or "-",
            completed_attempt.dispatch_state,
            len(content),
        )
        return ProviderResponse(
            content=content,
            attempt=completed_attempt,
            finish_reason=finish_reason,
        )

    def close(self) -> None:
        """LiteLLM owns its provider clients; there is no local resource to close."""

    def stream(self, request: ProviderRequest) -> Iterator[ProviderEvent]:
        """Streaming is intentionally deferred until the Transport streaming phase."""

        attempt = AttemptMeta(
            attempt_id=request.attempt_id,
            transport=self.transport_name,
            model=request.model,
            dispatch_state=DispatchState.NOT_SENT,
            terminal_status="streaming_unsupported",
        )
        raise ProviderTransportError(
            "LiteLLM streaming transport is not enabled in this phase",
            attempt=attempt,
            code="PROVIDER_STREAMING_UNSUPPORTED",
        )


def _replace_attempt(attempt: AttemptMeta, **changes: Any) -> AttemptMeta:
    return replace(attempt, **changes)


def _is_deepseek_endpoint(api_base: str | None) -> bool:
    return "deepseek.com" in (api_base or "").lower()


def _read_field(value: Any, name: str) -> Any:
    if isinstance(value, dict):
        return value.get(name)
    return getattr(value, name, None)


def _provider_request_id(response: Any) -> str | None:
    value = _read_field(response, "id")
    if value:
        return str(value)
    hidden = _read_field(response, "_hidden_params")
    if isinstance(hidden, dict):
        request_id = hidden.get("request_id") or hidden.get("request_id_header")
        if request_id:
            return str(request_id)
    return None


def _finish_reason(response: Any) -> str | None:
    choices = _read_field(response, "choices")
    if not isinstance(choices, list) or not choices:
        return None
    reason = _read_field(choices[0], "finish_reason")
    return str(reason) if reason is not None else None


def _content(response: Any) -> str:
    choices = _read_field(response, "choices")
    if not isinstance(choices, list) or not choices:
        raise ValueError("missing choices")
    message = _read_field(choices[0], "message")
    content = _read_field(message, "content")
    if isinstance(content, str):
        return content
    if content is None:
        raise ValueError("missing message content")
    if isinstance(content, list):
        parts: list[str] = []
        for part in content:
            text = _read_field(part, "text")
            if isinstance(text, str):
                parts.append(text)
        if parts:
            return "".join(parts)
    raise ValueError("unsupported message content")


def _map_usage(raw: Any) -> TokenUsage | None:
    if raw is None:
        return None
    prompt = _int_field(raw, "prompt_tokens")
    completion = _int_field(raw, "completion_tokens")
    total = _int_field(raw, "total_tokens")
    if prompt is None and completion is None and total is None:
        return None
    prompt_value = prompt or 0
    completion_value = completion or 0
    return TokenUsage(prompt_value, completion_value, total or prompt_value + completion_value)


def _int_field(value: Any, name: str) -> int | None:
    raw = _read_field(value, name)
    if raw is None:
        return None
    try:
        return int(raw)
    except (TypeError, ValueError):
        return None


def _error_code(exc: Exception) -> str:
    name = type(exc).__name__.lower()
    if "timeout" in name:
        return "UPSTREAM_TIMEOUT"
    if "ratelimit" in name:
        return "UPSTREAM_RATE_LIMITED"
    if "badrequest" in name or "invalidrequest" in name:
        return "UPSTREAM_BAD_REQUEST"
    if "authentication" in name or "permission" in name:
        return "UPSTREAM_AUTH_ERROR"
    if "connection" in name or "serviceunavailable" in name:
        return "UPSTREAM_CONNECTION_ERROR"
    return "UPSTREAM_MODEL_ERROR"


def _error_status(exc: Exception) -> str:
    return {
        "UPSTREAM_TIMEOUT": "timeout",
        "UPSTREAM_RATE_LIMITED": "provider_rejected",
        "UPSTREAM_BAD_REQUEST": "provider_rejected",
        "UPSTREAM_AUTH_ERROR": "provider_rejected",
        "UPSTREAM_CONNECTION_ERROR": "transport_error",
    }.get(_error_code(exc), "provider_error")
