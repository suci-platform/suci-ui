# Copyright (c) 2026 Ashutosh Sinha. All rights reserved. Sūci UI. Proprietary: see LICENSE.
"""Admin > Access explorer. Thin, as every console page: Sūci Server derives who may do what and why (the same derivation that enforces it) and
says no when the person may not ask; the console puts the three questions (why, who, what) and draws each answer's chains as plain sentences.
Beside them, for those who manage search at a node: whether it is searchable there, turning it off (applied at once) and proposing to turn it
on again (a second person approves on the changes page). The server's one-sentence refusals are shown as they are.
"""
from __future__ import annotations

from urllib.parse import urlencode

from fastapi import APIRouter, Form, Request
from fastapi.responses import HTMLResponse, RedirectResponse

from app.core.backend import BackendError
from app.routes.admin_routes import _gate, _refused
from app.routes.common import page

router = APIRouter(prefix="/admin/access")

QUESTIONS = ("why", "who", "what")
PERMISSIONS = ("READ", "WRITE", "CURATE", "ADMIN")
MIN_REASON = 10
FIELDS = {"why": ("principal", "node", "edition", "permission", "validAt", "knownAt"),
          "who": ("node", "permission", "group", "after", "validAt", "knownAt"),
          "what": ("principal", "permission", "under", "after", "validAt", "knownAt")}


def _status(e: BackendError) -> int:
    return e.status if 400 <= e.status < 600 else 502


def sentence(c: dict) -> str:
    """One chain as a sentence. Only words: the template escapes it."""
    how = {"DIRECT": "a grant made directly", "GROUP": "membership of " + " › ".join(c.get("groupPath") or []) if c.get("groupPath") else "a group",
           "ROLE": "the role " + str(c.get("role") or "") + (f" ({c['installation']})" if c.get("installation") else "")}.get(c.get("via"), "a grant")
    verb = "Denies" if c.get("effect") == "DENY" else "Allows"
    s = f"{verb} {str(c.get('permission') or '').lower()} at {c.get('atNode')} through {how}"
    if c.get("validFrom") or c.get("validTo"):
        s += " valid" + (f" from {c['validFrom']}" if c.get("validFrom") else "") + (f" until {c['validTo']}" if c.get("validTo") else "")
    if c.get("purpose"):
        s += f", for {c['purpose']}"
    if c.get("grantedBy"):
        s += f", granted by {c['grantedBy']}"
    return s + "."


def _decorate(o):
    """Adds `line` to every chain in the answer (nested under nodes, people and the agent's intersection)."""
    if isinstance(o, dict):
        if "via" in o and "atNode" in o:
            o["line"] = sentence(o)
        for v in o.values():
            _decorate(v)
    elif isinstance(o, list):
        for v in o:
            _decorate(v)
    return o


def _here(**kw) -> str:
    return "/admin/access" + ("?" + urlencode({k: v for k, v in kw.items() if v}) if any(kw.values()) else "")


def _view(request: Request, who, status_code: int = 200, **kw):
    form = {"permission": "READ", **{f: "" for f in ("principal", "node", "edition", "group", "under", "after", "validAt", "knownAt")}, **kw.pop("form", {})}
    return page(request, "access.html", who, status_code=status_code, form=form, permissions=PERMISSIONS, csrf=request.app.state.auth.csrf(who),
                min_reason=MIN_REASON, **kw)


@router.get("", response_class=HTMLResponse)
def access(request: Request, ask: str = "", node: str = "", index: str = ""):
    who, go = _gate(request, request.url.path + ("?" + request.url.query if request.url.query else ""))
    if go:
        return go
    q = request.query_params
    backend, extra = request.app.state.backend, {}
    form = {k: q.get(k, "").strip() for k in ("principal", "node", "edition", "group", "under", "after", "validAt", "knownAt")} | {"permission": q.get("permission") or "READ"}
    if index.strip():
        try:
            extra["indexing"] = backend.search_indexing(who, index.strip())
        except BackendError as e:
            extra.update(index_error=e.detail, index_status=_status(e))
        extra["index_node"] = index.strip()
    if ask in QUESTIONS:
        params = {k: form[k] for k in FIELDS[ask] if form[k]}
        try:
            extra["answer"] = _decorate(backend.access(who, ask, params))
            extra["asked"] = ask
        except BackendError as e:
            if e.status in (401, 503):
                return _refused(request, who, e, "Access explorer")
            return _view(request, who, _status(e), form=form, ask=ask, error=e.detail, **extra)
    return _view(request, who, form=form, ask=ask, notice={"off": "Search is off here. The passages were deleted.",
                 "proposed": "Proposed. A second person approves it on the changes page before search is on again."}.get(q.get("done", "")), **extra)


@router.post("/indexing")
def indexing(request: Request, node: str = Form(""), action: str = Form(""), reason: str = Form(""), understood: str = Form(""), csrf: str = Form("")):
    who, go = _gate(request, _here(index=node))
    if go:
        return go
    node, reason = node.strip(), reason.strip()
    def again(msg: str, status: int):
        return _view(request, who, status, form={"node": node}, index_node=node, index_error=msg, index_status=status, indexing=None)
    if not request.app.state.auth.csrf_ok(who, csrf):
        return again("This form has expired. Please try again.", 403)
    if action not in ("off", "on") or not node:
        return again("Choose a node and what to do first.", 400)
    if len(reason) < MIN_REASON:
        return again(f"Give a reason of at least {MIN_REASON} characters.", 400)
    if action == "off" and not understood:
        return again("Tick the box to confirm that turning search off deletes the passages there.", 400)
    try:
        request.app.state.backend.set_search_indexing(who, node, action == "on", reason)
    except BackendError as e:
        return again(e.detail, _status(e))
    return RedirectResponse(_here(index=node, done="off" if action == "off" else "proposed"), status_code=303)
