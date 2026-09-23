"""``python -m app.entrypoints.api`` — uvicorn bootstrap for SERVICE_NAME=api."""

from __future__ import annotations

import uvicorn

from app.core.config import get_settings
from app.entrypoints.secret_matrix import assert_process_secret_matrix


def main() -> None:
    settings = get_settings()
    # Fail before bind if local .env leaked model/sandbox keys into api.
    assert_process_secret_matrix(settings)
    uvicorn.run(
        "app.entrypoints.api:app",
        host="0.0.0.0",
        port=int(settings.api_port),
        factory=False,
    )


if __name__ == "__main__":
    main()
