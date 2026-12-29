# Copyright (c) 2026 Ashutosh Sinha. All rights reserved. Sūci UI. Proprietary: see LICENSE.
"""Library > Change feed. Thin, as every console page: Sūci Server decides what each person is told and keeps the feed; the console asks for
a page with the opaque cursor and draws it, newest first. The server says nothing about how much is left, so the console counts nothing.

Starting a feed makes a subscription on the server, so it is a form with a session-bound token; "Load more" asks for what follows the
cursor. The server's one-sentence refusals are shown as they are; what a person may not see is the "Nothing here" page.
"""
from __future__ import annotations

from urllib.parse import urlencode

from fastapi import APIRouter, Form, Request
from fastapi.responses import HTMLResponse, RedirectResponse

from app.core.backend import BackendError
from app.routes.admin_routes import _gate
from app.routes.common import not_found, page

router = APIRouter(prefix="/feed")

KINDS = ("volume.edition.changed", "ontology.published", "edition.published", "superseded", "quarantined", "released", "held", "unheld",
         "shredded", "window.opened", "window.closed", "acl.changed", "role.changed", "model.card.approved", "exam.completed")
EXPIRED = "This form has expired. Please try again."


def _draw(request: Request, who, under="", kinds="", cursor="", events=None, notice=None, status_code=200):
    more = "/feed?" + urlencode({k: v for k, v in (("cursor", cursor), ("under", under), ("kinds", kinds)) if v}) if cursor else None
    return page(request, "feed.html", who, status_code=status_code, under=under, chosen=kinds.split(",") if kinds else [], all_kinds=KINDS,
                cursor=cursor, events=events, more=more, notice=notice, csrf=request.app.state.auth.csrf(who))


def _pull(request: Request, who, under: str, kinds: str, cursor: str = ""):
    try:
        data = request.app.state.backend.feed_pull(who, cursor or None, under or None, kinds or None)
    except BackendError as e:
        if e.status == 403:
            return not_found(request, who)
        return _draw(request, who, under, kinds, notice=e.detail, status_code=e.status if 400 <= e.status < 600 else 502)
    return _draw(request, who, under, kinds, data.get("cursor") or "", list(reversed(data.get("events") or [])))


@router.get("", response_class=HTMLResponse)
def feed(request: Request, cursor: str = "", under: str = "", kinds: str = ""):
    query = urlencode({k: v for k, v in (("cursor", cursor), ("under", under), ("kinds", kinds)) if v})
    who, go = _gate(request, "/feed" + ("?" + query if query else ""))
    if go:
        return go
    return _pull(request, who, under, kinds, cursor) if cursor else _draw(request, who, under, kinds)


@router.post("/start", response_class=HTMLResponse)
def start(request: Request, under: str = Form(""), kinds: list[str] = Form([]), csrf: str = Form("")):
    who, go = _gate(request, "/feed")
    if go:
        return go
    under, chosen = under.strip(), ",".join(kinds)
    if not request.app.state.auth.csrf_ok(who, csrf):
        return _draw(request, who, under, chosen, notice=EXPIRED, status_code=403)
    return _pull(request, who, under, chosen)


@router.post("/stop")
def stop(request: Request, cursor: str = Form(""), csrf: str = Form("")):
    who, go = _gate(request, "/feed")
    if go:
        return go
    if not request.app.state.auth.csrf_ok(who, csrf):
        return _draw(request, who, notice=EXPIRED, status_code=403)
    try:
        request.app.state.backend.feed_close(who, cursor)
    except BackendError as e:
        if e.status == 403:
            return not_found(request, who)
        return _draw(request, who, notice=e.detail, status_code=e.status if 400 <= e.status < 600 else 502)
    return RedirectResponse("/feed", status_code=303)
