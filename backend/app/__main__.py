"""Run API with settings default port (local: 3001)."""

from __future__ import annotations

import uvicorn

from app.core.config import get_settings


def main() -> None:
    settings = get_settings()
    uvicorn.run(
        "app.main:app",
        host="0.0.0.0",
        port=settings.api_port,
        reload=settings.app_env in {"local", "development", "dev"},
    )


if __name__ == "__main__":
    main()
