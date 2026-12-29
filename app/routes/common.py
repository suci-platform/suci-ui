# Copyright (c) 2026 Ashutosh Sinha. All rights reserved. Sūci UI. Proprietary: see LICENSE.
"""What every route shares (as drishti-console's routes/common.py): the templates, the current person and a safe "next" address."""
from __future__ import annotations

from fastapi import Request
from fastapi.templating import Jinja2Templates

from app.core import shell_model
from app.core.auth import COOKIE
from app.core.themes import WEB

templates = Jinja2Templates(directory=WEB / "templates")


def ident(request: Request):
    """The signed-in person as Sūci Server knows them now, or None."""
    st = request.app.state
    return st.auth.current(request.cookies.get(COOKIE), st.backend)


def page(request: Request, name: str, who, status_code: int = 200, **kw):
    return templates.TemplateResponse(request, name, shell_model.build(request, who, request.app.state.backend, **kw), status_code=status_code)


def not_found(request: Request, who):
    """What a person may not see is answered as what does not exist: the plain "Nothing here" page, never a refusal."""
    return page(request, "not_found.html", who, status_code=404, href=request.url.path)


def safe_next(n: str | None) -> str:
    return n if n and n.startswith("/") and not n.startswith("//") and "\\" not in n else "/home"
