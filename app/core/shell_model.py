# Copyright (c) 2026 Ashutosh Sinha. All rights reserved. Sūci UI. Proprietary: see LICENSE.
"""The shell model (as drishti-console's core/shell_model.py): everything the page chrome draws, as plain data, built once per request.
The menus and tiles come from Sūci Server (GET /api/v1/shell), each item already decided for this person; the console adds only what is
its own: the themes, the version and which server answered. The chrome templates read only this model.
"""
from __future__ import annotations

import datetime as dt

from app.core.themes import DEFAULT_THEME, THEMES

VERSION = "0.1.0.dev0"


def build(request, ident, backend, **page) -> dict:
    """The context for one page. Signed out: the public chrome only. Signed in: the server's shell for this person."""
    model = {"request": request, "user": ident, "themes": THEMES, "default_theme": DEFAULT_THEME, "version": VERSION,
             "as_of": dt.date.today().isoformat(), "menus": [], "tiles": [], "cluster": backend.cluster_view(), "notice": None}
    if ident is not None:
        from app.core.backend import BackendError
        try:
            shell = backend.shell(ident)
            model["menus"], model["tiles"] = shell.get("menus", []), shell.get("tiles", [])
        except BackendError as e:
            model["notice"] = f"Sūci Server did not answer ({e.status}); menus will be back when it does."
        model["cluster"] = backend.cluster_view()
    return {**model, **page}
