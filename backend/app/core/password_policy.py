"""Password rules for new-user setup and reset. Login does not use these."""

from __future__ import annotations

import unicodedata

from app.core.errors import AppError

SETUP_PASSWORD_MIN = 8
SETUP_PASSWORD_MAX = 16


def _is_special(ch: str) -> bool:
    """Visible, not a letter, not a number, not whitespace, not a control."""
    if ch.isspace():
        return False
    category = unicodedata.category(ch)
    if category.startswith("C"):
        return False
    if category.startswith("L") or category.startswith("N"):
        return False
    return True


def validate_setup_password(password: str, *, field: str = "password") -> None:
    """8–16 code points, uppercase, lowercase, and at least one special character."""
    length = len(password)
    if length < SETUP_PASSWORD_MIN or length > SETUP_PASSWORD_MAX:
        raise AppError(
            code="VALIDATION_ERROR",
            message=(
                f"Password length must be between {SETUP_PASSWORD_MIN} "
                f"and {SETUP_PASSWORD_MAX}"
            ),
            status_code=400,
            details={
                "field": field,
                "min_length": SETUP_PASSWORD_MIN,
                "max_length": SETUP_PASSWORD_MAX,
            },
        )
    has_upper = any(unicodedata.category(ch) == "Lu" for ch in password)
    has_lower = any(unicodedata.category(ch) == "Ll" for ch in password)
    has_special = any(_is_special(ch) for ch in password)
    if not (has_upper and has_lower and has_special):
        raise AppError(
            code="VALIDATION_ERROR",
            message=(
                "Password must include an uppercase letter, a lowercase letter, "
                "and a special character"
            ),
            status_code=400,
            details={"field": field},
        )


def passwords_match(password: str, confirm: str) -> None:
    if password != confirm:
        raise AppError(
            code="VALIDATION_ERROR",
            message="Password confirmation does not match",
            status_code=400,
            details={"field": "password_confirm"},
        )
