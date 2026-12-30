# Copyright (c) 2026 Ashutosh Sinha. All rights reserved. Sūci UI. Proprietary: see LICENSE.
"""Library > Stacks and Receiving Dock. Thin, as every console page: Sūci Server says what is under a node, what this person may do
there, and refuses the rest; the console draws its answers, posts forms back (each with a session-bound token), and streams uploads
through to the Dock.

Stacks: browse Libraries > Wings > Stacks > Volumes, add a node (with directory.manage), see a Volume's Editions (with content.read)
and upload a new Edition (with content.write). Dock: the person's uploads, newest first, each with its steps; one upload's page follows
its progress until it is done.
"""
from __future__ import annotations

import datetime as dt
import re
from urllib.parse import urlencode

from fastapi import APIRouter, File, Form, Request, UploadFile
from fastapi.responses import HTMLResponse, JSONResponse, RedirectResponse

from app.core.backend import BackendError
from app.routes import asof
from app.routes.admin_routes import _gate, _refused, crumbs
from app.routes.common import page

router = APIRouter()

MAX_UPLOAD = 100 * 1024 * 1024          # the console's own limit for one upload through the browser (larger files: the API or suci-admin)
ATTR = {"LIBRARY": "o", "WING": "ou", "STACK": "ou", "VOLUME": "cn"}
DONE = {"created": "Created.", "uploaded": "Received: the Dock is taking it in. It appears here when it is done."}
CLASSES = ["", "PUBLIC", "INTERNAL", "CONFIDENTIAL", "RESTRICTED"]


def rdn_for(type_: str, name: str) -> str:
    """The node's own part of the Call Number, from its name (RFC 4514 escapes)."""
    v = re.sub(r'([,+"\\<>;=])', r"\\\1", name.strip())
    v = ("\\" + v) if v.startswith(("#", " ")) else v
    return f"{ATTR[type_]}={v}"


def _here(path: str, under: str | None) -> str:
    return path + ("?" + urlencode({"under": under}) if under else "")


def _stacks(request: Request, who, under: str | None, notice: str | None = None, status_code: int = 200, form: dict | None = None):
    backend = request.app.state.backend
    try:
        model = backend.stacks(who, under, request.query_params.get("after"))
    except BackendError as e:
        return _refused(request, who, e, "Stacks")
    node = model.get("node")
    editions, recent, marks, more_marks = [], [], [], False
    when = asof.pair(request.query_params.get("validAt"), request.query_params.get("knownAt"))
    if node and node["type"] == "VOLUME":
        if node["you"]["read"]:
            try:
                editions = list(reversed(backend.editions(who, under, when.params or None)))
            except BackendError as e:
                editions = []
                if when.on:                  # a time was asked for: say why there is no answer (too many at once, a time not yet come)
                    notice, status_code = e.detail, e.status if 400 <= e.status < 600 else 502
            try:
                ticks = backend.ticks(who, under) or {}
                marks, more_marks = ticks.get("marks", []), bool(ticks.get("truncated"))
            except BackendError:
                pass                         # a server without ticks, or one that is busy: a plain axis
        if node["you"]["write"] and not when.on:
            try:
                recent = backend.acquisitions(who, under, 10)
            except BackendError:
                recent = []
    kinds = node.get("mayHold", []) if node else ["LIBRARY"]       # what may go here: the server's rule, never the console's
    return page(request, "stacks.html", who, status_code=status_code, under=under, node=node, children=model.get("children", []),
                more=model.get("next"), crumbs=crumbs(under), editions=editions, recent=recent, kinds=kinds, classes=CLASSES,
                csrf=request.app.state.auth.csrf(who), asof=when, marks=marks, more_marks=more_marks, notice=notice or DONE.get(request.query_params.get("done", "")), form=form or {}, now=dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
                max_mb=_max_mb(node), can_make_library=bool({"*", "directory.manage"} & set(who.powers or ())))


@router.get("/stacks", response_class=HTMLResponse)
def stacks(request: Request, under: str | None = None):
    who, go = _gate(request, _here("/stacks", under))
    return go or _stacks(request, who, under or None)


@router.post("/stacks/new")
def new_node(request: Request, name: str = Form(...), type: str = Form(...), rdn: str = Form(""), under: str = Form(""), csrf: str = Form("")):
    who, go = _gate(request, _here("/stacks", under or None))
    if go:
        return go
    form = {"name": name, "type": type, "rdn": rdn}
    if not request.app.state.auth.csrf_ok(who, csrf):
        return _stacks(request, who, under or None, "This form has expired. Please try again.", 403, form)
    if type not in ATTR or not name.strip():
        return _stacks(request, who, under or None, "Give the node a name and a type.", 400, form)
    try:
        made = request.app.state.backend.create_node(who, under or None, rdn.strip() or rdn_for(type, name), type, name.strip())
    except BackendError as e:
        return _stacks(request, who, under or None, e.detail, e.status if 400 <= e.status < 600 else 502, form)
    return RedirectResponse("/stacks?" + urlencode({"under": made["callNumber"], "done": "created"}), status_code=303)


def _max_mb(node) -> float:
    """The largest upload offered here: the server's limit for this Volume, and never above the console's own."""
    limit = min(int((node or {}).get("maxUploadBytes") or MAX_UPLOAD), MAX_UPLOAD)
    mb = limit / (1024 * 1024)
    return int(mb) if mb >= 1 else round(mb, 2)


@router.post("/stacks/upload")
async def upload(request: Request, file: UploadFile = File(...), under: str = Form(...), classification: str = Form(""),
                 effective_at: str = Form(""), expires_at: str = Form(""), csrf: str = Form("")):
    who, go = _gate(request, _here("/stacks", under))
    if go:
        return go
    form = {"classification": classification, "effective_at": effective_at, "expires_at": expires_at}
    if not request.app.state.auth.csrf_ok(who, csrf):
        return _stacks(request, who, under, "This form has expired. Please try again.", 403, form)
    content = await file.read(MAX_UPLOAD + 1)
    if len(content) > MAX_UPLOAD:
        return _stacks(request, who, under, f"This file is over {MAX_UPLOAD // (1024 * 1024)} MB: upload it through the API or suci-admin.", 413, form)
    if not content:
        return _stacks(request, who, under, "This file is empty.", 400, form)
    try:
        got = request.app.state.backend.upload(who, under, file.filename or "upload", content, file.content_type, classification or None,
                                               _instant(effective_at), _instant(expires_at))
    except BackendError as e:
        return _stacks(request, who, under, e.detail, e.status if 400 <= e.status < 600 else 502, form)
    acquired = (got or {}).get("acquisition") or {}
    if acquired.get("acquisitionId"):
        return RedirectResponse(f"/dock/{acquired['acquisitionId']}", status_code=303)
    return RedirectResponse("/stacks?" + urlencode({"under": under, "done": "uploaded"}), status_code=303)


def _instant(local: str) -> str | None:
    """A browser's datetime-local (no zone) as UTC: the form says the times are UTC."""
    local = local.strip()
    if not local:
        return None
    return local + (":00" if len(local) == 16 else "") + "Z"


# ------------------------------------------------------------------------------------------------------------------------------- dock
@router.get("/dock", response_class=HTMLResponse)
def dock(request: Request):
    who, go = _gate(request, "/dock")
    if go:
        return go
    try:
        rows = request.app.state.backend.acquisitions(who, None, 100)
    except BackendError as e:
        return _refused(request, who, e, "Receiving Dock")
    counts = {s: sum(1 for r in rows if r["state"] == s) for s in ("RUNNING", "DONE", "FAILED")}
    return page(request, "dock.html", who, rows=rows, counts=counts)


@router.get("/dock/{acquisition_id}", response_class=HTMLResponse)
def acquisition(request: Request, acquisition_id: str):
    who, go = _gate(request, f"/dock/{acquisition_id}")
    if go:
        return go
    try:
        a = request.app.state.backend.acquisition(who, acquisition_id)
    except BackendError as e:
        return _refused(request, who, e, "Receiving Dock")
    return page(request, "dock_one.html", who, a=a, crumbs=crumbs(a.get("volume")))


@router.get("/dock/{acquisition_id}/progress")
def progress(request: Request, acquisition_id: str):
    """For the upload's page to follow its steps: the server's view of it, as JSON (the browser polls; any console node answers)."""
    who, go = _gate(request, f"/dock/{acquisition_id}")
    if go:
        return JSONResponse({"detail": "sign in again"}, status_code=401)
    try:
        return request.app.state.backend.acquisition(who, acquisition_id)
    except BackendError as e:
        return JSONResponse({"detail": e.detail}, status_code=e.status)
