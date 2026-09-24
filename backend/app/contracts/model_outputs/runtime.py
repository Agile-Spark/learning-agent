"""Provider-independent model output decoding and validation."""

from __future__ import annotations

import json
from dataclasses import dataclass
from typing import Any, Generic, TypeVar

from pydantic import BaseModel, ValidationError

from .definitions import ContractDefinition
from .errors import (
    ModelContractMismatch,
    ModelOutputInvalid,
    ModelOutputTruncated,
    safe_validation_errors,
)
from .refs import ContractRef, ProviderCapabilities

T = TypeVar("T", bound=BaseModel)


@dataclass(frozen=True, slots=True)
class ValidatedOutput(Generic[T]):
    contract: ContractDefinition
    value: T
    usage: dict[str, int] | None = None
    provider_request_id: str | None = None

    @property
    def contract_ref(self) -> ContractRef:
        return self.contract.pinned_ref

    def model_dump(self) -> dict[str, Any]:
        return self.value.model_dump(mode="json")


class ModelOutputRuntime:
    def compile_response_format(
        self,
        definition: ContractDefinition,
        capabilities: ProviderCapabilities,
    ) -> dict[str, Any] | None:
        return definition.compile_response_format(capabilities)

    def decode_and_validate(
        self,
        definition: ContractDefinition,
        payload: Any,
        *,
        finish_reason: str | None = None,
        truncated: bool = False,
        usage: dict[str, int] | None = None,
        provider_request_id: str | None = None,
    ) -> ValidatedOutput[BaseModel]:
        if truncated or finish_reason == "length":
            raise ModelOutputTruncated(
                "model output was truncated",
                details={"contract_ref": definition.pinned_ref.model_dump()},
            )
        data = self._decode_payload(definition, payload)
        try:
            value = definition.model.model_validate(data)
        except ValidationError as exc:
            raise ModelContractMismatch(
                "model output does not match the registered contract",
                details={
                    "contract_ref": definition.pinned_ref.model_dump(),
                    "errors": safe_validation_errors(exc.errors()),
                },
            ) from exc
        return ValidatedOutput(
            contract=definition,
            value=value,
            usage=usage,
            provider_request_id=provider_request_id,
        )

    @staticmethod
    def _decode_payload(definition: ContractDefinition, payload: Any) -> Any:
        if isinstance(payload, BaseModel):
            return payload.model_dump(mode="python")
        if isinstance(payload, bytes):
            try:
                payload = payload.decode("utf-8")
            except UnicodeDecodeError as exc:
                raise ModelOutputInvalid("model output is not valid UTF-8") from exc
        if isinstance(payload, str):
            if definition.format_kind == "text":
                return {"text": payload}
            try:
                return json.loads(payload)
            except json.JSONDecodeError as exc:
                raise ModelOutputInvalid(
                    "model output is not valid JSON",
                    details={"format_kind": definition.format_kind},
                ) from exc
        if isinstance(payload, dict | list):
            return payload
        raise ModelOutputInvalid(
            "model output payload has an unsupported type",
            details={"payload_type": type(payload).__name__},
        )


default_runtime = ModelOutputRuntime()


def compile_response_format(
    definition: ContractDefinition,
    capabilities: ProviderCapabilities,
) -> dict[str, Any] | None:
    """Compile one contract for a provider without exposing provider SDK types."""

    return default_runtime.compile_response_format(definition, capabilities)


def decode_and_validate(
    definition: ContractDefinition,
    payload: Any,
    *,
    finish_reason: str | None = None,
    truncated: bool = False,
    usage: dict[str, int] | None = None,
    provider_request_id: str | None = None,
) -> ValidatedOutput[BaseModel]:
    """Decode and validate one provider payload using the shared runtime."""

    return default_runtime.decode_and_validate(
        definition,
        payload,
        finish_reason=finish_reason,
        truncated=truncated,
        usage=usage,
        provider_request_id=provider_request_id,
    )
