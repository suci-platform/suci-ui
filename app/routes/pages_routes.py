# Copyright (c) 2026 Ashutosh Sinha. All rights reserved. Sūci UI. Proprietary: see LICENSE.
"""My account, and every page the menus name that is not built yet: the server marks those `planned` with the sprint that builds them,
so opening one explains what it will do instead of failing. Anything else is a proper "not found" page. Registered last."""
from __future__ import annotations

from fastapi import APIRouter, Request
from fastapi.responses import HTMLResponse, RedirectResponse

from app.core.backend import BackendError
from app.routes.common import ident, page

router = APIRouter()


@router.get("/account", response_class=HTMLResponse)
def account(request: Request):
    who = ident(request)
    if who is None:
        return RedirectResponse("/login?next=/account", status_code=303)
    try:
        me = request.app.state.backend.me(who)
    except BackendError:
        me = {"username": who.user, "displayName": who.display, "roles": list(who.roles), "powers": list(who.powers)}
    return page(request, "account.html", who, me=me, powers=sorted(p for p in me.get("powers", []) if p != "*"),
                every=("*" in me.get("powers", [])))


def _entry(shell_menus: list, tiles: list, href: str) -> dict | None:
    for m in shell_menus:
        for it in m.get("items", []):
            if not it.get("separator") and it.get("href") == href:
                return {"label": it.get("label"), "note": it.get("note"), "icon": it.get("icon"), "planned": it.get("planned"), "menu": m.get("label")}
    for t in tiles:
        if t.get("href") == href:
            return {"label": t.get("title"), "note": t.get("text"), "icon": t.get("icon"), "planned": t.get("planned"), "menu": None}
    return None


@router.get("/{path:path}", response_class=HTMLResponse, include_in_schema=False)
def anything_else(request: Request, path: str):
    who = ident(request)
    href = "/" + path.rstrip("/")
    if who is None:
        return RedirectResponse(f"/login?next={href}", status_code=303) if href.startswith(("/admin", "/stacks", "/dock")) else \
            page(request, "not_found.html", None, status_code=404, href=href)
    try:
        shell = request.app.state.backend.shell(who)
    except BackendError:
        shell = {}
    entry = _entry(shell.get("menus", []), shell.get("tiles", []), href)
    if entry and entry.get("planned"):
        return page(request, "planned.html", who, entry=entry, href=href, sprint=entry["planned"].lstrip("S"))
    return page(request, "not_found.html", who, status_code=404, href=href)
