"""Shared adapter bridge from provider payloads to model output contracts."""

from __future__ import annotations

from dataclasses import replace
from typing import Literal

from app.contracts.model_outputs import (
    ContractRef,
    ModelOutputError,
    ProviderCapabilities,
    default_registry,
    default_runtime,
)
from app.core.errors import AppError
from app.ports.model_gateway import ModelRequest, ModelResponse

OutputEnforcement = Literal["strict", "json_object"]


def contract_ref_for_enforcement(
    ref: ContractRef,
    enforcement: OutputEnforcement,
) -> ContractRef:
    """Resolve an explicit output-enforcement variant without silent fallback."""

    if enforcement == "strict" or ref.version.endswith(".json_object"):
        return ref
    definition = default_registry.resolve(ref)
    if definition.format_kind != "structured_json" or definition.enforcement != "strict":
        return ref
    return ContractRef(
        id=ref.id,
        version=f"{ref.version}.json_object",
        schema_hash=ref.schema_hash or definition.schema_hash,
    )


def validate_response_if_requested(
    request: ModelRequest,
    response: ModelResponse,
    *,
    finish_reason: str | None = None,
    enforcement: OutputEnforcement = "strict",
) -> ModelResponse:
    """Validate an opt-in response without exposing provider payloads to callers."""

    ref = request.output_contract_ref
    if ref is None:
        return response
    try:
        effective_ref = contract_ref_for_enforcement(ref, enforcement)
        definition = default_registry.resolve(effective_ref)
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
    *,
    enforcement: OutputEnforcement = "strict",
) -> dict[str, object] | None:
    """Compile an opt-in contract for a provider, mapping failures to AppError."""

    ref = request.output_contract_ref
    if ref is None:
        return None
    try:
        effective_ref = contract_ref_for_enforcement(ref, enforcement)
        definition = default_registry.resolve(effective_ref)
        return default_runtime.compile_response_format(definition, capabilities)
    except ModelOutputError as exc:
        raise AppError(
            code=exc.code,
            message=exc.message,
            status_code=502,
            details=exc.details,
        ) from exc
