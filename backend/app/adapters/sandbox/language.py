"""MVP language whitelist (镇岳 T6.1): Python 3.12.x only."""

from __future__ import annotations

import re

ALLOWED_LANGUAGE_FAMILY = "python"
ALLOWED_PYTHON_MAJOR_MINOR = (3, 12)

# Accept: python, Python, python3, python3.12, python3.12.1, py312, etc.
_PYTHON_RE = re.compile(
    r"^py(thon)?(?P<major>\d+)?(?:\.(?P<minor>\d+))?(?:\.(?P<patch>\d+))?$",
    re.IGNORECASE,
)


def normalize_language(language: str | None) -> str:
    """Return canonical language label; empty/None → python (MVP default)."""
    raw = (language or "").strip()
    if not raw:
        return "python"
    return raw.lower()


def is_allowed_language(language: str | None) -> bool:
    """True iff language is missing (default Python) or Python 3.12.x."""
    label = normalize_language(language)
    if label in {"python", "py"}:
        return True
    match = _PYTHON_RE.match(label.replace(" ", ""))
    if match is None:
        return False
    major = match.group("major")
    minor = match.group("minor")
    if major is None:
        # bare "python" already handled; "python3" without minor → reject (not 3.12 pin)
        # Actually "python3" means major=3, minor=None — treat as too loose → reject
        # Spec: Python 3.12.x 钉扎. Bare "python" is the default alias we accept.
        return False
    major_i = int(major)
    if major_i != ALLOWED_PYTHON_MAJOR_MINOR[0]:
        return False
    if minor is None:
        # python3 alone is not an explicit 3.12 pin
        return False
    return int(minor) == ALLOWED_PYTHON_MAJOR_MINOR[1]


def language_rejection_detail(language: str | None) -> dict[str, str]:
    return {
        "language": normalize_language(language) or "(empty)",
        "allowed": "python | python3.12.x",
        "reason": "MVP language whitelist (镇岳 T6.1)",
    }
