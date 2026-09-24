"""Errors raised while compiling or validating model output contracts."""

from __future__ import annotations

from collections.abc import Sequence
from typing import Any


class ModelOutputError(ValueError):
    """Safe, machine-readable model output failure."""

    code = "MODEL_OUTPUT_ERROR"

    def __init__(self, message: str, *, details: dict[str, Any] | None = None) -> None:
        self.message = message
        self.details = details or {}
        super().__init__(message)


class ModelStructuredOutputUnsupported(ModelOutputError):
    code = "MODEL_STRUCTURED_OUTPUT_UNSUPPORTED"


class ModelOutputInvalid(ModelOutputError):
    code = "MODEL_OUTPUT_INVALID"


class ModelOutputTruncated(ModelOutputError):
    code = "MODEL_OUTPUT_TRUNCATED"


class ModelContractMismatch(ModelOutputError):
    code = "MODEL_CONTRACT_MISMATCH"


class ModelRepairExhausted(ModelOutputError):
    code = "MODEL_REPAIR_EXHAUSTED"


class UnknownModelContract(ModelOutputError):
    code = "MODEL_CONTRACT_UNKNOWN"


def safe_validation_errors(errors: Sequence[Any]) -> list[dict[str, Any]]:
    """Strip values and contexts that could contain user or provider payloads."""

    safe: list[dict[str, Any]] = []
    for error in errors[:32]:
        item: dict[str, Any] = {}
        if "loc" in error:
            item["loc"] = [str(part) for part in error["loc"]]
        for key in ("type", "msg"):
            if key in error:
                item[key] = str(error[key])
        safe.append(item)
    return safe
