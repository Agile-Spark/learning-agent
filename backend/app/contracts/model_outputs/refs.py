"""Stable identifiers and format capability declarations."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

FormatKind = Literal["structured_json", "text", "tool_args", "content_parts"]
Enforcement = Literal["strict", "json_object", "none"]


class ContractRef(BaseModel):
    """Immutable contract identity; schema hash is optional for caller pinning."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    id: str = Field(min_length=1, max_length=96, pattern=r"^[A-Za-z][A-Za-z0-9_.-]*$")
    version: str = Field(min_length=1, max_length=32, pattern=r"^[A-Za-z0-9][A-Za-z0-9._-]*$")
    schema_hash: str | None = Field(default=None, pattern=r"^[0-9a-f]{64}$")

    @property
    def key(self) -> tuple[str, str]:
        return self.id, self.version

    def without_hash(self) -> ContractRef:
        return ContractRef(id=self.id, version=self.version)


@dataclass(frozen=True, slots=True)
class ProviderCapabilities:
    """Provider wire capabilities, independent of any business role."""

    provider: str = "unknown"
    model: str = "unknown"
    strict_json_schema: bool = False
    json_object: bool = False
    tool_call: bool = False
    content_parts: bool = False
    text: bool = True
    streaming_structured: bool = False
    max_schema_bytes: int = 64_000
    schema_features: frozenset[str] = frozenset()

    def supports(self, kind: FormatKind, enforcement: Enforcement) -> bool:
        if kind == "text":
            return self.text and enforcement == "none"
        if kind == "tool_args":
            return self.tool_call and enforcement == "strict" and self.strict_json_schema
        if kind == "content_parts":
            return self.content_parts and enforcement == "strict"
        if enforcement == "strict":
            return self.strict_json_schema
        if enforcement == "json_object":
            return self.json_object
        return False
