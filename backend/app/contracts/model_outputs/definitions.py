"""Contract definitions and compiled provider formats."""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass
from typing import Any

from pydantic import BaseModel

from .errors import ModelStructuredOutputUnsupported
from .refs import ContractRef, Enforcement, FormatKind, ProviderCapabilities


def canonical_schema(model: type[BaseModel]) -> dict[str, Any]:
    return model.model_json_schema(mode="serialization")


def schema_hash_for(model: type[BaseModel]) -> str:
    payload = json.dumps(
        canonical_schema(model),
        ensure_ascii=False,
        sort_keys=True,
        separators=(",", ":"),
    ).encode("utf-8")
    return hashlib.sha256(payload).hexdigest()


@dataclass(frozen=True, slots=True)
class ContractDefinition:
    ref: ContractRef
    model: type[BaseModel]
    format_kind: FormatKind = "structured_json"
    enforcement: Enforcement = "strict"
    streaming_safe: bool = False
    repairable: bool = True

    def __post_init__(self) -> None:
        if not issubclass(self.model, BaseModel):
            raise TypeError("contract model must subclass pydantic BaseModel")
        if self.ref.schema_hash and self.ref.schema_hash != schema_hash_for(self.model):
            raise ValueError("contract ref schema_hash does not match the contract model")
        if self.format_kind == "text" and self.enforcement != "none":
            raise ValueError("text contracts must use enforcement='none'")
        if self.format_kind != "text" and self.enforcement == "none":
            raise ValueError("structured contracts require strict or json_object enforcement")

    @property
    def schema_hash(self) -> str:
        return schema_hash_for(self.model)

    @property
    def pinned_ref(self) -> ContractRef:
        return ContractRef(id=self.ref.id, version=self.ref.version, schema_hash=self.schema_hash)

    def schema(self) -> dict[str, Any]:
        return canonical_schema(self.model)

    def compile_response_format(self, capabilities: ProviderCapabilities) -> dict[str, Any] | None:
        if not capabilities.supports(self.format_kind, self.enforcement):
            raise ModelStructuredOutputUnsupported(
                "provider does not support requested model output format",
                details={
                    "contract_ref": self.ref.model_dump(exclude_none=True),
                    "format_kind": self.format_kind,
                    "enforcement": self.enforcement,
                    "provider": capabilities.provider,
                    "model": capabilities.model,
                },
            )
        if self.format_kind == "text":
            return None
        schema = self.schema()
        schema_bytes = len(json.dumps(schema, ensure_ascii=False, separators=(",", ":")).encode())
        if schema_bytes > capabilities.max_schema_bytes:
            raise ModelStructuredOutputUnsupported(
                "contract schema exceeds provider limit",
                details={
                    "contract_ref": self.ref.model_dump(exclude_none=True),
                    "schema_bytes": schema_bytes,
                    "max_schema_bytes": capabilities.max_schema_bytes,
                },
            )
        if self.format_kind == "tool_args":
            return {
                "type": "tool_call",
                "name": (
                    f"{self.ref.id}_{self.ref.version}"
                    .replace(".", "_")
                    .replace("-", "_")
                ),
                "parameters": schema,
                "strict": self.enforcement == "strict",
            }
        if self.format_kind == "content_parts":
            return {
                "type": "json_schema",
                "json_schema": {
                    "name": self.ref.id,
                    "schema": schema,
                    "strict": True,
                },
            }
        if self.enforcement == "json_object":
            return {"type": "json_object"}
        return {
            "type": "json_schema",
            "json_schema": {"name": self.ref.id, "schema": schema, "strict": True},
        }
