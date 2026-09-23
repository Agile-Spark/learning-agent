"""API process entry — ASGI app with L1 secret-matrix gate on create_app."""

from __future__ import annotations

from app.main import create_app

# Import-time factory: L1 assert lives inside create_app (K-02).
app = create_app()
