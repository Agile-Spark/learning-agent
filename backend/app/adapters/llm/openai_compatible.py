"""OpenAI Chat Completions compatible ModelGateway (MVP-5.1 T-AI-1).

HTTP only via OpenAI-compatible ``/chat/completions``. No Learner Store writes.
Missing live config raises ``MODEL_CONFIG_MISSING`` — never silent Fake fallback.
"""

from __future__ import annotations

import json
import logging
import time
from collections.abc import Iterator
from typing import Any
from urllib.parse import urljoin

import httpx

from app.adapters.llm.contract_validation import (
    compile_response_format_if_requested,
    validate_response_if_requested,
)
from app.adapters.llm.prompt_registry import system_prompt_for
from app.contracts.model_outputs import ProviderCapabilities
from app.core.config import Settings, get_settings, is_placeholder_secret
from app.core.errors import AppError
from app.ports.model_gateway import ModelRequest, ModelResponse, TokenUsage

logger = logging.getLogger("learningagent.llm.openai_compatible")


def _missing_live_fields(settings: Settings) -> list[str]:
    missing: list[str] = []
    if not (settings.model_base_url or "").strip():
        missing.append("MODEL_BASE_URL")
    key = (settings.model_api_key or "").strip()
    if not key or is_placeholder_secret(key):
        missing.append("MODEL_API_KEY")
    if not (settings.model_name or "").strip():
        missing.append("MODEL_NAME")
    return missing


def raise_model_config_missing(
    *,
    missing_fields: list[str],
    gateway_mode: str,
    role: str | None = None,
    surface: str | None = None,
) -> None:
    """Raise the canonical live-config failure (no return)."""
    details: dict[str, Any] = {
        "missing_fields": missing_fields,
        "gateway_mode": gateway_mode,
    }
    if role:
        details["role"] = role
    if surface:
        details["surface"] = surface
    raise AppError(
        code="MODEL_CONFIG_MISSING",
        message=(
            "AI model gateway is not configured; set MODEL_BASE_URL, "
            "MODEL_API_KEY, and MODEL_NAME for live mode"
        ),
        status_code=503,
        details=details,
    )


class OpenAICompatibleModelGateway:
    """Live adapter: Chat Completions + JSON object responses."""

    def __init__(
        self,
        settings: Settings | None = None,
        *,
        http_client: httpx.Client | None = None,
    ) -> None:
        self._settings = settings or get_settings()
        self._owned_client = http_client is None
        self._client = http_client

    def close(self) -> None:
        if self._owned_client and self._client is not None:
            self._client.close()
            self._client = None

    def complete(self, request: ModelRequest) -> ModelResponse:
        settings = self._settings
        if settings.effective_model_gateway_mode != "live":
            raise AppError(
                code="UPSTREAM_MODEL_ERROR",
                message="OpenAICompatibleModelGateway requires MODEL_GATEWAY_MODE=live",
                status_code=502,
                details={"gateway_mode": settings.effective_model_gateway_mode},
            )

        missing = _missing_live_fields(settings)
        if missing:
            surface = (
                "profile_chat"
                if request.role == "profile_chat"
                else "classroom"
                if request.role in {"teaching_decision", "teaching_reply"}
                else None
            )
            raise_model_config_missing(
                missing_fields=missing,
                gateway_mode="live",
                role=request.role,
                surface=surface,
            )

        model_name = settings.model_name_for_role(request.role)
        timeout_ms = (
            request.timeout_ms
            if request.timeout_ms is not None
            else settings.model_timeout_ms_for_role(request.role)
        )
        max_tokens = (
            request.max_output_tokens
            if request.max_output_tokens is not None
            else settings.model_max_output_tokens
        )
        max_retries = (
            request.max_retries if request.max_retries is not None else settings.model_max_retries
        )

        messages = self._build_messages(request)
        response_format = compile_response_format_if_requested(
            request,
            ProviderCapabilities(
                provider=settings.model_provider,
                model=model_name,
                strict_json_schema=settings.model_strict_json_schema,
                json_object=settings.model_json_object,
                tool_call=settings.model_tool_call,
                content_parts=settings.model_content_parts,
                streaming_structured=settings.model_streaming_structured,
                max_schema_bytes=settings.model_max_schema_bytes,
            ),
        )
        started = time.perf_counter()
        try:
            payload, provider_req_id = self._chat_completions(
                model=model_name,
                messages=messages,
                max_tokens=max_tokens,
                timeout_ms=timeout_ms,
                max_retries=max_retries,
                role=request.role,
                response_format=response_format,
            )
        except AppError:
            raise
        except httpx.TimeoutException as exc:
            raise AppError(
                code="UPSTREAM_TIMEOUT",
                message="Upstream model request timed out",
                status_code=504,
                details={"role": request.role, "timeout_ms": timeout_ms},
            ) from exc
        except httpx.HTTPError as exc:
            logger.warning(
                "model_http_error role=%s err_type=%s",
                request.role,
                type(exc).__name__,
            )
            raise AppError(
                code="UPSTREAM_MODEL_ERROR",
                message="Upstream model HTTP transport failed",
                status_code=502,
                details={"role": request.role},
            ) from exc

        content = self._extract_message_content(payload)
        structured = self._parse_structured(content, role=request.role)
        finish_reason = self._extract_finish_reason(payload)

        # One-shot recovery: empty / non-JSON content is common with reasoning models.
        if structured is None:
            try:
                payload, provider_req_id = self._chat_completions(
                    model=model_name,
                    messages=messages
                    + [
                        {
                            "role": "user",
                            "content": (
                                "Reply with ONLY one valid JSON object matching the "
                                "schema in the system prompt. No markdown, no prose."
                            ),
                        }
                    ],
                    max_tokens=max(max_tokens, 1024),
                    timeout_ms=timeout_ms,
                    max_retries=0,
                    role=request.role,
                    response_format=response_format,
                )
                content = self._extract_message_content(payload)
                structured = self._parse_structured(content, role=request.role)
                finish_reason = self._extract_finish_reason(payload)
            except AppError:
                structured = None

        # Optional alternate model on continued structured parse failure.
        if structured is None and settings.model_fallback_name:
            try:
                payload, provider_req_id = self._chat_completions(
                    model=settings.model_fallback_name,
                    messages=messages
                    + [
                        {
                            "role": "user",
                            "content": (
                                "Your previous reply was not valid JSON. "
                                "Reply with ONLY the required JSON object."
                            ),
                        }
                    ],
                    max_tokens=max(max_tokens, 1024),
                    timeout_ms=timeout_ms,
                    max_retries=0,
                    role=request.role,
                    response_format=response_format,
                )
                content = self._extract_message_content(payload)
                structured = self._parse_structured(content, role=request.role)
                finish_reason = self._extract_finish_reason(payload)
                model_name = settings.model_fallback_name
            except AppError:
                structured = None

        if structured is None:
            preview = (content or "")[:120]
            logger.warning(
                "model_structured_parse_failed role=%s finish_reason=%s "
                "content_len=%s preview=%r",
                request.role,
                finish_reason,
                len(content or ""),
                preview,
            )
            raise AppError(
                code="UPSTREAM_MODEL_ERROR",
                message="Upstream model returned unparseable structured output",
                status_code=502,
                details={
                    "role": request.role,
                    "finish_reason": finish_reason,
                    "content_empty": not bool((content or "").strip()),
                },
            )

        usage = self._map_usage(payload.get("usage"))
        latency_ms = int((time.perf_counter() - started) * 1000)
        logger.info(
            "model_complete role=%s model=%s latency_ms=%s "
            "prompt_tokens=%s completion_tokens=%s provider_req=%s",
            request.role,
            model_name,
            latency_ms,
            usage.prompt_tokens,
            usage.completion_tokens,
            provider_req_id or "-",
        )
        response = ModelResponse(
            structured=structured,
            prompt_ref=request.prompt_ref,
            usage=usage,
            raw_model_ref=f"openai_compatible://{model_name}:{provider_req_id or 'na'}",
        )
        return validate_response_if_requested(
            request,
            response,
            finish_reason=finish_reason,
        )

    def stream(self, request: ModelRequest) -> Iterator[Any]:
        """Token stream. Failure here is the attempt's failure — no buffered fallback."""

        from app.application.visible_stream import USER_VISIBLE_ROLES, VisibleGrowth

        settings = self._settings
        self._require_live(request)
        model_name = settings.model_name_for_role(request.role)
        timeout_ms = (
            request.timeout_ms
            if request.timeout_ms is not None
            else settings.model_timeout_ms_for_role(request.role)
        )
        max_tokens = (
            request.max_output_tokens
            if request.max_output_tokens is not None
            else settings.model_max_output_tokens
        )
        messages = self._build_messages(request)
        response_format = compile_response_format_if_requested(
            request,
            ProviderCapabilities(
                provider=settings.model_provider,
                model=model_name,
                strict_json_schema=settings.model_strict_json_schema,
                json_object=settings.model_json_object,
                tool_call=settings.model_tool_call,
                content_parts=settings.model_content_parts,
                streaming_structured=settings.model_streaming_structured,
                max_schema_bytes=settings.model_max_schema_bytes,
            ),
        )
        if request.output_contract_ref is not None and not settings.model_streaming_structured:
            raise AppError(
                code="MODEL_STRUCTURED_OUTPUT_UNSUPPORTED",
                message="Provider does not support streaming structured output",
                status_code=502,
                details={
                    "contract_ref": request.output_contract_ref.model_dump(),
                    "provider": settings.model_provider,
                    "model": model_name,
                    "streaming_structured": False,
                },
            )
        growth = VisibleGrowth(request.role)
        sink: list[tuple[str, TokenUsage, str | None, bool, str | None]] = []
        try:
            yield from self._iter_provider_text(
                model=model_name,
                messages=messages,
                max_tokens=max_tokens,
                timeout_ms=timeout_ms,
                role=request.role,
                growth=growth,
                sink=sink,
                response_format=response_format,
            )
        except AppError:
            raise
        except httpx.TimeoutException as exc:
            raise AppError(
                code="UPSTREAM_TIMEOUT",
                message="Upstream model request timed out",
                status_code=504,
                details={"role": request.role, "timeout_ms": timeout_ms},
            ) from exc
        except httpx.HTTPError as exc:
            raise AppError(
                code="UPSTREAM_MODEL_ERROR",
                message="Upstream model HTTP transport failed",
                status_code=502,
                details={"role": request.role},
            ) from exc
        if not sink:
            raise AppError(
                code="UPSTREAM_MODEL_ERROR",
                message="Upstream model stream produced no result",
                status_code=502,
                details={"role": request.role},
            )
        content, usage, provider_req_id, saw_delta, finish_reason = sink[0]

        structured = self._parse_structured(content, role=request.role)
        if structured is None:
            raise AppError(
                code="UPSTREAM_MODEL_ERROR",
                message="Upstream model returned unparseable structured output",
                status_code=502,
                details={"role": request.role, "content_empty": not bool(content.strip())},
            )
        if request.role in USER_VISIBLE_ROLES and not saw_delta:
            raise AppError(
                code="UPSTREAM_MODEL_ERROR",
                message="Upstream model did not stream incremental output",
                status_code=502,
                details={"role": request.role},
            )
        response = ModelResponse(
            structured=structured,
            prompt_ref=request.prompt_ref,
            usage=usage,
            raw_model_ref=f"openai_compatible://{model_name}:{provider_req_id or 'na'}",
        )
        yield validate_response_if_requested(
            request,
            response,
            finish_reason=finish_reason,
        )

    def _require_live(self, request: ModelRequest) -> None:
        settings = self._settings
        if settings.effective_model_gateway_mode != "live":
            raise AppError(
                code="UPSTREAM_MODEL_ERROR",
                message="OpenAICompatibleModelGateway requires MODEL_GATEWAY_MODE=live",
                status_code=502,
                details={"gateway_mode": settings.effective_model_gateway_mode},
            )
        missing = _missing_live_fields(settings)
        if missing:
            surface = (
                "profile_chat"
                if request.role == "profile_chat"
                else "classroom"
                if request.role in {"teaching_decision", "teaching_reply"}
                else None
            )
            raise_model_config_missing(
                missing_fields=missing,
                gateway_mode="live",
                role=request.role,
                surface=surface,
            )

    def _iter_provider_text(
        self,
        *,
        model: str,
        messages: list[dict[str, str]],
        max_tokens: int,
        timeout_ms: int,
        role: str,
        growth: Any,
        sink: list[tuple[str, TokenUsage, str | None, bool, str | None]],
        response_format: dict[str, Any] | None = None,
    ) -> Any:
        from app.application.visible_stream import StreamDelta

        settings = self._settings
        base_url = (settings.model_base_url or "").rstrip("/") + "/"
        url = urljoin(base_url, "chat/completions")
        body: dict[str, Any] = {
            "model": model,
            "messages": messages,
            "max_tokens": max_tokens,
            "temperature": 0.2,
            "stream": True,
        }
        body["response_format"] = response_format or {"type": "json_object"}
        if "deepseek.com" in (settings.model_base_url or "").lower():
            body["thinking"] = {"type": "disabled"}
        headers = {
            "Authorization": f"Bearer {settings.model_api_key}",
            "Content-Type": "application/json",
        }
        timeout_s = max(timeout_ms, 1) / 1000.0
        client = self._client_or_create(timeout_s)
        saw_delta = False
        parts: list[str] = []
        usage = TokenUsage()
        provider_req_id: str | None = None
        finish_reason: str | None = None
        iterator: Iterator[StreamDelta]
        with client.stream("POST", url, headers=headers, json=body, timeout=timeout_s) as response:
            if response.status_code >= 400:
                raise AppError(
                    code="UPSTREAM_MODEL_ERROR",
                    message="Upstream model rejected the stream",
                    status_code=502,
                    details={"role": role, "provider_status": response.status_code},
                )
            provider_req_id = response.headers.get("x-request-id")
            for line in response.iter_lines():
                if not line or not str(line).startswith("data:"):
                    continue
                data = str(line)[5:].strip()
                if data == "[DONE]":
                    break
                try:
                    payload = json.loads(data)
                except json.JSONDecodeError:
                    continue
                if not isinstance(payload, dict):
                    continue
                if payload.get("id"):
                    provider_req_id = str(payload.get("id"))
                choices = payload.get("choices")
                if isinstance(choices, list) and choices and isinstance(choices[0], dict):
                    choice = choices[0]
                    if isinstance(choice.get("finish_reason"), str):
                        finish_reason = choice["finish_reason"]
                    delta = choice.get("delta")
                    if isinstance(delta, dict):
                        piece = delta.get("content")
                        if isinstance(piece, str) and piece:
                            saw_delta = True
                            parts.append(piece)
                            iterator = iter(growth.feed("".join(parts)))
                            yield from iterator
                mapped = self._map_usage(payload.get("usage"))
                if mapped.total_tokens:
                    usage = mapped
        sink.append(("".join(parts), usage, provider_req_id, saw_delta, finish_reason))

    def _client_or_create(self, timeout_s: float) -> httpx.Client:
        if self._client is not None:
            return self._client
        self._client = httpx.Client(timeout=timeout_s)
        return self._client

    def _chat_completions(
        self,
        *,
        model: str,
        messages: list[dict[str, str]],
        max_tokens: int,
        timeout_ms: int,
        max_retries: int,
        role: str,
        response_format: dict[str, Any] | None = None,
    ) -> tuple[dict[str, Any], str | None]:
        settings = self._settings
        base_url = (settings.model_base_url or "").rstrip("/") + "/"
        url = urljoin(base_url, "chat/completions")
        body: dict[str, Any] = {
            "model": model,
            "messages": messages,
            "max_tokens": max_tokens,
            "temperature": 0.2,
        }
        body["response_format"] = response_format or {"type": "json_object"}
        # DeepSeek thinking mode often exhausts max_tokens in reasoning_content and
        # returns empty message.content (HTTP 200 → unparseable). Disable for JSON.
        if "deepseek.com" in (settings.model_base_url or "").lower():
            body["thinking"] = {"type": "disabled"}
        headers = {
            "Authorization": f"Bearer {settings.model_api_key}",
            "Content-Type": "application/json",
        }
        timeout_s = max(timeout_ms, 1) / 1000.0
        client = self._client_or_create(timeout_s)
        attempts = max(0, max_retries) + 1
        last_error: Exception | None = None
        for attempt in range(attempts):
            try:
                response = client.post(
                    url,
                    headers=headers,
                    json=body,
                    timeout=timeout_s,
                )
            except httpx.TimeoutException:
                raise
            except httpx.HTTPError as exc:
                last_error = exc
                if attempt + 1 >= attempts:
                    raise
                continue

            if response.status_code == 429:
                raise AppError(
                    code="RATE_LIMITED",
                    message="Upstream model rate limited",
                    status_code=429,
                    details={"scope": "model", "role": role},
                )
            if response.status_code >= 500:
                last_error = AppError(
                    code="UPSTREAM_MODEL_ERROR",
                    message="Upstream model returned server error",
                    status_code=502,
                    details={
                        "role": role,
                        "provider_status": response.status_code,
                    },
                )
                if attempt + 1 >= attempts:
                    raise last_error
                continue
            if response.status_code >= 400:
                raise AppError(
                    code="UPSTREAM_MODEL_ERROR",
                    message="Upstream model rejected the request",
                    status_code=502,
                    details={
                        "role": role,
                        "provider_status": response.status_code,
                    },
                )

            data = response.json()
            if not isinstance(data, dict):
                raise AppError(
                    code="UPSTREAM_MODEL_ERROR",
                    message="Upstream model returned non-object JSON",
                    status_code=502,
                    details={"role": role},
                )
            provider_req_id = None
            if isinstance(data.get("id"), str):
                provider_req_id = data["id"][:64]
            return data, provider_req_id

        if last_error is not None:
            raise last_error
        raise AppError(
            code="UPSTREAM_MODEL_ERROR",
            message="Upstream model call failed",
            status_code=502,
            details={"role": role},
        )

    def _build_messages(self, request: ModelRequest) -> list[dict[str, str]]:
        """Assemble messages with trusted system + partitioned untrusted context."""
        system = system_prompt_for(request.role)
        repair_instruction = request.context.get("_repair_instruction")
        if isinstance(repair_instruction, str) and repair_instruction.strip():
            system += (
                "\n"
                + repair_instruction.strip()
                + " Return only the corrected JSON object; do not explain the fix."
            )
        # Context partitions stay labeled; untrusted_* never elevated to system.
        context_blob = {
            "prompt_ref": request.prompt_ref.to_dict(),
            "model_policy_ref": request.model_policy_ref,
            "partitions": _sanitize_context_partitions(request.context),
        }
        return [
            {"role": "system", "content": system},
            {
                "role": "user",
                "content": json.dumps(context_blob, ensure_ascii=False),
            },
        ]

    @staticmethod
    def _extract_finish_reason(payload: dict[str, Any]) -> str | None:
        choices = payload.get("choices")
        if not isinstance(choices, list) or not choices:
            return None
        first = choices[0]
        if not isinstance(first, dict):
            return None
        reason = first.get("finish_reason")
        return reason if isinstance(reason, str) else None

    @staticmethod
    def _extract_message_content(payload: dict[str, Any]) -> str:
        choices = payload.get("choices")
        if not isinstance(choices, list) or not choices:
            return ""
        first = choices[0]
        if not isinstance(first, dict):
            return ""
        message = first.get("message")
        if not isinstance(message, dict):
            return ""
        content = message.get("content")
        if isinstance(content, str):
            return content
        # Some providers return multimodal content parts.
        if isinstance(content, list):
            parts: list[str] = []
            for part in content:
                if isinstance(part, str):
                    parts.append(part)
                elif isinstance(part, dict) and isinstance(part.get("text"), str):
                    parts.append(part["text"])
            return "".join(parts)
        return ""

    @staticmethod
    def _parse_structured(content: str, *, role: str) -> dict[str, Any] | None:
        text = content.strip()
        if not text:
            return None
        # Tolerate accidental markdown fences.
        if text.startswith("```"):
            lines = text.split("\n")
            if lines and lines[0].startswith("```"):
                lines = lines[1:]
            if lines and lines[-1].strip() == "```":
                lines = lines[:-1]
            text = "\n".join(lines).strip()
        data = OpenAICompatibleModelGateway._loads_json_object(text)
        if data is None:
            logger.warning("model_json_parse_failed role=%s", role)
        return data

    @staticmethod
    def _loads_json_object(text: str) -> dict[str, Any] | None:
        try:
            data = json.loads(text)
        except json.JSONDecodeError:
            # Extract first JSON object if model added prose around it.
            start = text.find("{")
            end = text.rfind("}")
            if start < 0 or end <= start:
                return None
            try:
                data = json.loads(text[start : end + 1])
            except json.JSONDecodeError:
                return None
        return data if isinstance(data, dict) else None

    @staticmethod
    def _map_usage(raw: Any) -> TokenUsage:
        if not isinstance(raw, dict):
            return TokenUsage(0, 0, 0)
        prompt = int(raw.get("prompt_tokens") or 0)
        completion = int(raw.get("completion_tokens") or 0)
        total = int(raw.get("total_tokens") or (prompt + completion))
        return TokenUsage(prompt, completion, total)


def _sanitize_context_partitions(context: dict[str, Any]) -> dict[str, Any]:
    """Pass through labeled partitions; drop obviously oversized blobs."""
    allowed_keys = (
        "trusted_curriculum",
        "untrusted_user",
        "learner_summary",
        "graph_state",
        "committed_decision",
        "recent_turns_truncated",
    )
    out: dict[str, Any] = {}
    for key in allowed_keys:
        if key in context:
            out[key] = context[key]
    # Preserve other non-secret keys with a soft size cap via JSON length.
    for key, value in context.items():
        if key in out:
            continue
        if key.startswith("secret") or key.endswith("_api_key"):
            continue
        out[key] = value
    serialized = json.dumps(out, ensure_ascii=False, default=str)
    if len(serialized) > 48_000:
        # Prefer keeping trusted + untrusted + committed only.
        slim = {
            k: out[k]
            for k in (
                "trusted_curriculum",
                "untrusted_user",
                "committed_decision",
                "learner_summary",
            )
            if k in out
        }
        return slim
    return out


__all__ = [
    "OpenAICompatibleModelGateway",
    "raise_model_config_missing",
]
