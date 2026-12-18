# Copyright (c) 2026 Ashutosh Sinha. All rights reserved. Sūci UI. Proprietary: see LICENSE.
"""Application factory (as drishti-console's core/app.py): one FastAPI app serving the pages, the static files and the Sūci Sutras."""
from __future__ import annotations

from pathlib import Path

import httpx
from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles

from app.core.auth import Auth
from app.core.backend import make_client
from app.core.config import Settings, load_settings
from app.core.shell_model import VERSION
from app.core.themes import WEB

SUTRAS = Path(__file__).resolve().parent.parent.parent / "sutras"


def create_app(settings: Settings | None = None, transport: httpx.BaseTransport | None = None) -> FastAPI:
    """transport: tests answer for Sūci Server without a network."""
    settings = settings or load_settings()
    app = FastAPI(title="Sūci UI", version=VERSION)
    app.state.settings = settings
    app.state.auth = Auth(settings)
    app.state.backend = make_client(settings.servers, settings.zone, transport)

    from drishti_rachana.adapters.fastapi import RachanaRouter
    rachana = RachanaRouter(sutras=SUTRAS)

    @rachana.table("shelves", key=["shelf"], title="Shelves")
    def shelves():
        """Sprint 0 sample rows; from Release 1 the rows come from Sūci Server under the reader's Library Card."""
        return [
            {"shelf": "Model Risk", "volumes": 0, "call_number": "ou=Model Risk,ou=Risk,o=Bank"},
            {"shelf": "Credit Policy", "volumes": 0, "call_number": "ou=Credit Policy,ou=Risk,o=Bank"},
        ]

    from app.routes import auth_routes, home_routes
    app.include_router(rachana, prefix="/suci")
    app.mount("/static", StaticFiles(directory=WEB / "static"), name="static")
    app.include_router(home_routes.router)
    app.include_router(auth_routes.router)

    @app.get("/health")
    def health():
        return {"status": "ok", "product": "Sūci UI"}

    return app
