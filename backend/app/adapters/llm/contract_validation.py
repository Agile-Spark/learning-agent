"""Shared adapter bridge from provider payloads to model output contracts."""

from __future__ import annotations

from dataclasses import replace

from app.contracts.model_outputs import (
    ModelOutputError,
    ProviderCapabilities,
    default_registry,
    default_runtime,
)
from app.core.errors import AppError
from app.ports.model_gateway import ModelRequest, ModelResponse


def validate_response_if_requested(
    request: ModelRequest,
    response: ModelResponse,
    *,
    finish_reason: str | None = None,
) -> ModelResponse:
    """Validate an opt-in response without exposing provider payloads to callers."""

    ref = request.output_contract_ref
    if ref is None:
        return response
    try:
        definition = default_registry.resolve(ref)
        usage = response.usage.to_dict() if response.usage is not None else None
        validated = default_runtime.decode_and_validate(
            definition,
            response.structured,
            finish_reason=finish_reason,
            usage=usage,
            provider_request_id=response.raw_model_ref,
        )
    except ModelOutputError as exc:
        raise AppError(
            code=exc.code,
            message=exc.message,
            status_code=502,
            details=exc.details,
        ) from exc
    return replace(
        response,
        structured=validated.model_dump(),
        output_contract_ref=validated.contract_ref,
        validated_output=validated,
    )


def compile_response_format_if_requested(
    request: ModelRequest,
    capabilities: ProviderCapabilities,
) -> dict[str, object] | None:
    """Compile an opt-in contract for a provider, mapping failures to AppError."""

    ref = request.output_contract_ref
    if ref is None:
        return None
    try:
        definition = default_registry.resolve(ref)
        return default_runtime.compile_response_format(definition, capabilities)
    except ModelOutputError as exc:
        raise AppError(
            code=exc.code,
            message=exc.message,
            status_code=502,
            details=exc.details,
        ) from exc
