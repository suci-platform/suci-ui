# Copyright (c) 2026 Ashutosh Sinha. All rights reserved. Sūci UI. Proprietary: see LICENSE.
"""Application factory (as drishti-console's core/app.py): one FastAPI app serving the pages, the static files and the Sūci Sutras."""
from __future__ import annotations

import logging
from pathlib import Path

import httpx
from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles

from app.core.auth import Auth
from app.core.backend import make_client
from app.core.config import Settings, load_settings
from app.core.shell_model import VERSION
from app.core.themes import WEB

log = logging.getLogger("suci.console")
SUTRAS = Path(__file__).resolve().parent.parent.parent / "sutras"


def _with_admin_rows(settings: Settings, backend, auth: Auth) -> Settings:
    """The server's Admin rows for the console (layer 3), read once at start; without a server the files' values hold."""
    from app.core.backend import BackendError
    if not auth.enabled:
        return settings
    try:
        rows = backend.console_settings(auth.service())
    except BackendError as e:
        log.warning("Admin override rows not read (%s); the files' values hold", e)
        return settings
    if rows:
        log.info("Admin override rows in force: %s", sorted(rows))
    return settings.with_rows(rows or {})


def create_app(settings: Settings | None = None, transport: httpx.BaseTransport | None = None) -> FastAPI:
    """transport: tests answer for Sūci Server without a network."""
    settings = (settings or load_settings()).check()
    app = FastAPI(title="Sūci UI", version=VERSION)
    backend = make_client(settings.servers, settings.get("backend.zone"), transport)
    settings = _with_admin_rows(settings, backend, Auth(settings)).check()
    app.state.settings = settings
    app.state.auth = Auth(settings)
    app.state.backend = backend

    from drishti_rachana.adapters.fastapi import RachanaRouter
    rachana = RachanaRouter(sutras=SUTRAS)

    @rachana.table("shelves", key=["shelf"], title="Shelves")
    def shelves():
        """Sprint 0 sample rows; from Release 1 the rows come from Sūci Server under the reader's Library Card."""
        return [
            {"shelf": "Model Risk", "volumes": 0, "call_number": "ou=Model Risk,ou=Risk,o=Bank"},
            {"shelf": "Credit Policy", "volumes": 0, "call_number": "ou=Credit Policy,ou=Risk,o=Bank"},
        ]

    from app.routes import auth_routes, home_routes, admin_routes, pages_routes, people_routes, stacks_routes, ontologies_routes, holdshelf_routes, graph_routes, approvals_routes, search_routes, access_routes, feed_routes, exam_routes, shelves_routes, rooms_routes, time_routes, embed_routes, ripple_routes, walls_routes, records_routes, privacy_routes, workflow_routes
    app.include_router(rachana, prefix="/suci")
    app.mount("/static", StaticFiles(directory=WEB / "static"), name="static")
    app.include_router(home_routes.router)
    app.include_router(auth_routes.router)
    app.include_router(admin_routes.router)
    app.include_router(stacks_routes.router)
    app.include_router(people_routes.router)
    app.include_router(ontologies_routes.router)
    app.include_router(holdshelf_routes.router)
    app.include_router(graph_routes.router)
    app.include_router(approvals_routes.router)
    app.include_router(search_routes.router)
    app.include_router(access_routes.router)
    app.include_router(feed_routes.router)
    app.include_router(exam_routes.router)
    app.include_router(shelves_routes.router)
    app.include_router(rooms_routes.router)
    app.include_router(time_routes.router)
    app.include_router(embed_routes.router)
    app.include_router(ripple_routes.router)
    app.include_router(walls_routes.router)
    app.include_router(records_routes.router)
    app.include_router(privacy_routes.router)
    app.include_router(workflow_routes.router)

    @app.get("/health")
    def health():
        return {"status": "ok", "product": "Sūci UI"}

    app.include_router(pages_routes.router)          # last: My account, planned pages and "not found" catch every other path
    return app
