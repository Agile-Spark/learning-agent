"""Registry for immutable model output contracts."""

from __future__ import annotations

from collections.abc import Iterable

from .definitions import ContractDefinition
from .errors import ModelContractMismatch, UnknownModelContract
from .refs import ContractRef


class ContractRegistry:
    def __init__(self, definitions: Iterable[ContractDefinition] = ()) -> None:
        self._definitions: dict[tuple[str, str], ContractDefinition] = {}
        for definition in definitions:
            self.register(definition)

    def register(self, definition: ContractDefinition) -> ContractDefinition:
        key = definition.ref.key
        existing = self._definitions.get(key)
        if existing is not None:
            if (
                existing.schema_hash != definition.schema_hash
                or existing.format_kind != definition.format_kind
                or existing.enforcement != definition.enforcement
                or existing.streaming_safe != definition.streaming_safe
                or existing.repairable != definition.repairable
            ):
                raise ValueError(f"contract {key!r} is already registered with another definition")
            return existing
        self._definitions[key] = definition
        return definition

    def resolve(self, ref: ContractRef | str, version: str | None = None) -> ContractDefinition:
        contract_ref = self._coerce_ref(ref, version)
        definition = self._definitions.get(contract_ref.key)
        if definition is None:
            raise UnknownModelContract(
                "model output contract is not registered",
                details={"contract_ref": contract_ref.model_dump(exclude_none=True)},
            )
        if contract_ref.schema_hash and contract_ref.schema_hash != definition.schema_hash:
            raise ModelContractMismatch(
                "model output contract schema hash does not match registry",
                details={
                    "contract_ref": contract_ref.model_dump(exclude_none=True),
                    "registered_schema_hash": definition.schema_hash,
                },
            )
        return definition

    def all(self) -> tuple[ContractDefinition, ...]:
        return tuple(self._definitions.values())

    @staticmethod
    def _coerce_ref(ref: ContractRef | str, version: str | None) -> ContractRef:
        if isinstance(ref, ContractRef):
            return ref
        if version is None:
            raise ValueError("version is required when resolving a string contract id")
        return ContractRef(id=ref, version=version)
