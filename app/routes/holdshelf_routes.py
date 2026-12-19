# Copyright (c) 2026 Ashutosh Sinha. All rights reserved. Sūci UI. Proprietary: see LICENSE.
"""Library > Hold Shelf. Thin, as every console page: an Edition that failed the SHACL gate waits on the Hold Shelf. Sūci Server decides who
may review and release, and says so in each answer's `you` flags; the console draws those answers and posts forms (each with a
session-bound token) back. Buttons appear only where the server said the person may act, and the server's one-sentence refusals are shown
as they are. The report is Turtle and is always shown as escaped text.

Pages: the holds under a node (chosen by browsing the Stacks), one hold (report, SHA-256, bindings used) with Revalidate, and Release and
Withdraw, each through a confirm page that asks for a reason of at least 10 characters.
"""
from __future__ import annotations

from urllib.parse import urlencode

from fastapi import APIRouter, Form, Request
from fastapi.responses import HTMLResponse, RedirectResponse

from app.core.backend import BackendError
from app.routes.admin_routes import _gate, _refused, crumbs
from app.routes.common import page

router = APIRouter(prefix="/holdshelf")

MIN_REASON = 10
DONE = {"revalidated": "Validated again and passed. The Edition is published and queued for the graph.", "released": "Released.",
        "withdrawn": "Withdrawn. The Edition stays hidden."}
ACTIONS = {"release": "Release", "withdraw": "Withdraw"}


def _status(e: BackendError) -> int:
    return e.status if 400 <= e.status < 600 else 502


def _list(request: Request, who, under: str | None):
    backend = request.app.state.backend
    try:
        browse = backend.stacks(who, under, request.query_params.get("after"))
        holds = backend.holds(who, under).get("holds", []) if under else None
    except BackendError as e:
        return _refused(request, who, e, "Hold Shelf")
    return page(request, "holdshelf.html", who, under=under, children=browse.get("children", []), more=browse.get("next"), holds=holds,
                crumbs=crumbs(under), notice=DONE.get(request.query_params.get("done", "")))


@router.get("", response_class=HTMLResponse)
def holdshelf(request: Request, under: str | None = None):
    who, go = _gate(request, "/holdshelf" + ("?" + urlencode({"under": under}) if under else ""))
    return go or _list(request, who, under or None)


def _path(hold_id: str) -> str:
    return "/holdshelf/hold?" + urlencode({"id": hold_id})


def _hold(request: Request, who, hold_id: str, notice: str | None = None, status_code: int = 200):
    try:
        h = request.app.state.backend.hold(who, hold_id)
    except BackendError as e:
        return _refused(request, who, e, "Hold")
    return page(request, "holdshelf_hold.html", who, status_code=status_code, h=h, you=h.get("you") or {}, csrf=request.app.state.auth.csrf(who),
                notice=notice or DONE.get(request.query_params.get("done", "")), min_reason=MIN_REASON)


@router.get("/hold", response_class=HTMLResponse)
def hold(request: Request, id: str = ""):
    who, go = _gate(request, _path(id))
    return go or _hold(request, who, id)


@router.post("/revalidate")
def revalidate(request: Request, id: str = Form(...), csrf: str = Form("")):
    who, go = _gate(request, _path(id))
    if go:
        return go
    if not request.app.state.auth.csrf_ok(who, csrf):
        return _hold(request, who, id, "This form has expired. Please try again.", 403)
    try:
        result = request.app.state.backend.hold_act(who, id, "revalidate")
    except BackendError as e:
        return _hold(request, who, id, e.detail, _status(e))
    if (result or {}).get("resolution") == "REVALIDATED":
        return RedirectResponse(_path(id) + "&done=revalidated", status_code=303)
    return _hold(request, who, id, "It was checked again and still does not pass: see the report.")


def _ask(request, who, id, action, reason, notice=None, status_code=200):
    return page(request, "holdshelf_confirm.html", who, status_code=status_code, id=id, action=action, label=ACTIONS[action], reason=reason,
                csrf=request.app.state.auth.csrf(who), notice=notice, min_reason=MIN_REASON)


@router.post("/confirm", response_class=HTMLResponse)
def confirm(request: Request, id: str = Form(...), action: str = Form(...), reason: str = Form(""), csrf: str = Form("")):
    """Release and Withdraw: the first step checks the reason and shows the confirm page; nothing changes yet."""
    who, go = _gate(request, _path(id))
    if go:
        return go
    if not request.app.state.auth.csrf_ok(who, csrf):
        return _hold(request, who, id, "This form has expired. Please try again.", 403)
    if action not in ACTIONS:
        return _hold(request, who, id, "Choose what to do first.", 400)
    reason = reason.strip()
    if len(reason) < MIN_REASON:
        return _hold(request, who, id, f"Give a reason of at least {MIN_REASON} characters.", 400)
    return _ask(request, who, id, action, reason)


@router.post("/act")
def act(request: Request, id: str = Form(...), action: str = Form(...), reason: str = Form(""), csrf: str = Form("")):
    who, go = _gate(request, _path(id))
    if go:
        return go
    if not request.app.state.auth.csrf_ok(who, csrf):
        return _hold(request, who, id, "This form has expired. Please try again.", 403)
    if action not in ACTIONS:
        return _hold(request, who, id, "Choose what to do first.", 400)
    reason = reason.strip()
    if len(reason) < MIN_REASON:
        return _hold(request, who, id, f"Give a reason of at least {MIN_REASON} characters.", 400)
    try:
        request.app.state.backend.hold_act(who, id, action, reason)
    except BackendError as e:
        return _hold(request, who, id, e.detail, _status(e))
    return RedirectResponse(_path(id) + "&done=" + ("released" if action == "release" else "withdrawn"), status_code=303)
