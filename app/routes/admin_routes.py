# Copyright (c) 2026 Ashutosh Sinha. All rights reserved. Sūci UI. Proprietary: see LICENSE.
"""Admin > Directory, Roles and Audit log. Thin, as every console page: Sūci Server decides who may see and change what, and refuses the
rest; the console draws its answers and posts forms (each carrying a session-bound token) back to it.

What sets these pages apart: one screen answers "who holds what here, and why" (held here, inherited from above, or held further
down); a request for oneself waits visibly for a second person; administrators see what a node holds, never what a document says; and
every read through system-admin is flagged on its own list.
"""
from __future__ import annotations

import datetime as dt
import re

from fastapi import APIRouter, Form, Request
from fastapi.responses import HTMLResponse, RedirectResponse
from urllib.parse import urlencode

from app.core.backend import BackendError
from app.routes.common import ident, page

router = APIRouter(prefix="/admin")

DONE = {"granted": "Role granted.", "proposed": "Requested. A second person holding change.approve approves it before it takes effect.",
        "approved": "Approved: the role is in force.", "ended": "The role has ended. History keeps it."}
_RDN = re.compile(r"(?<!\\),")


def crumbs(cn: str | None) -> list[dict]:
    """A Call Number's ancestry, root first: [{label, cn}]."""
    if not cn:
        return []
    rdns = _RDN.split(cn)
    return [{"label": rdns[i].split("=", 1)[-1].replace("\\,", ","), "cn": ",".join(rdns[i:])} for i in range(len(rdns) - 1, -1, -1)]


def window(n: dict) -> tuple[str, str]:
    """The latest edition's visibility now: (state, words). Presentation only: the server holds and enforces the windows."""
    if not n.get("editions"):
        return "none", "no editions"
    now = dt.datetime.now(dt.timezone.utc)
    eff, exp = _t(n.get("effectiveAt")), _t(n.get("expiresAt"))
    if eff and eff > now:
        return "sched", f"scheduled · visible from {eff:%Y-%m-%d %H:%M}"
    if exp and exp <= now:
        return "exp", f"expired {exp:%Y-%m-%d} · hidden, kept"
    return "live", "live" + (f" · until {exp:%Y-%m-%d}" if exp else "")


def _t(s):
    return dt.datetime.fromisoformat(s.replace("Z", "+00:00")) if s else None


def _gate(request: Request, path: str):
    who = ident(request)
    return (who, None) if who else (None, RedirectResponse("/login?" + urlencode({"next": path}), status_code=303))


def _refused(request, who, e: BackendError, title: str):
    words = {403: "This needs a role you do not hold here.", 404: "Not found.", 503: "Sūci Server is not answering; try again shortly."}
    return page(request, "admin_message.html", who, status_code=e.status if e.status in (403, 404, 503) else 502, title=title,
                message=words.get(e.status, "Sūci Server refused this."), detail=e.detail)


# ---------------------------------------------------------------------------------------------------------------------------- directory
@router.get("/directory", response_class=HTMLResponse)
def directory(request: Request, under: str | None = None):
    who, go = _gate(request, request.url.path + ("?" + request.url.query if request.url.query else ""))
    if go:
        return go
    try:
        nodes = request.app.state.backend.admin_directory(who, under)
    except BackendError as e:
        return _refused(request, who, e, "Directory")
    for n in nodes:
        n["state"], n["window"] = window(n)
    here = nodes[0] if under and nodes else None
    return page(request, "admin_directory.html", who, under=under, here=here, rows=nodes[1:] if here else nodes, crumbs=crumbs(under))


# -------------------------------------------------------------------------------------------------------------------------------- roles
def _roles(request: Request, who, at: str | None, notice: str | None = None, status_code: int = 200, form: dict | None = None):
    try:
        model = request.app.state.backend.admin_roles(who, at)
    except BackendError as e:
        return _refused(request, who, e, "Roles")
    groups = {"HERE": [], "INHERITED": [], "BELOW": []}
    for h in model["holders"]:
        groups[h["relation"]].append(h)
    roles = model["roles"]
    grantable = [r for r in roles if r["level"] == "NODE" and at] + [r for r in roles if r["level"] == "PLATFORM" and model["you"]["grantPlatform"]]
    return page(request, "admin_roles.html", who, status_code=status_code, at=at, crumbs=crumbs(at), groups=groups, roles=roles,
                grantable=grantable, requests=model["requests"], you=model["you"], csrf=request.app.state.auth.csrf(who),
                notice=notice or DONE.get(request.query_params.get("done", "")), form=form or {})


@router.get("/roles", response_class=HTMLResponse)
def roles(request: Request, at: str | None = None):
    who, go = _gate(request, request.url.path + ("?" + request.url.query if request.url.query else ""))
    return go or _roles(request, who, at)


def _back(at: str | None, done: str) -> RedirectResponse:
    q = {"done": done, **({"at": at} if at else {})}
    return RedirectResponse("/admin/roles?" + urlencode(q), status_code=303)


def _post(request: Request, at: str | None, csrf: str, action, done: str, form: dict | None = None):
    who, go = _gate(request, "/admin/roles")
    if go:
        return go
    if not request.app.state.auth.csrf_ok(who, csrf):
        return _roles(request, who, at, "This form has expired. Please try again.", 403, form)
    try:
        answer = action(who)
    except BackendError as e:
        return _roles(request, who, at, e.detail, e.status if 400 <= e.status < 600 else 502, form)
    return _back(at, "proposed" if (answer or {}).get("state") == "PROPOSED" else done)


@router.post("/roles/grant")
def grant(request: Request, principal: str = Form(...), role: str = Form(...), scope: str = Form(""), reason: str = Form(""),
          at: str = Form(""), csrf: str = Form("")):
    form = {"principal": principal, "role": role, "reason": reason}
    return _post(request, at or None, csrf, lambda who: request.app.state.backend.grant_role(who, principal.strip(), role, scope.strip() or None, reason),
                 "granted", form)


@router.post("/roles/requests/{change_id}/approve")
def approve(request: Request, change_id: str, at: str = Form(""), csrf: str = Form("")):
    return _post(request, at or None, csrf, lambda who: request.app.state.backend.approve_role(who, change_id), "approved")


@router.post("/roles/assignments/{assignment_id}/end")
def end(request: Request, assignment_id: str, at: str = Form(""), csrf: str = Form("")):
    return _post(request, at or None, csrf, lambda who: request.app.state.backend.end_role(who, assignment_id), "ended")


# -------------------------------------------------------------------------------------------------------------------------------- audit
@router.get("/audit", response_class=HTMLResponse)
def audit(request: Request, days: int = 7, privileged: bool = False):
    who, go = _gate(request, request.url.path + ("?" + request.url.query if request.url.query else ""))
    if go:
        return go
    days = days if days in (1, 7, 30, 90, 365) else 7
    try:
        log = request.app.state.backend.admin_audit(who, days, privileged)
    except BackendError as e:
        return _refused(request, who, e, "Audit log")
    return page(request, "admin_audit.html", who, log=log, days=days, privileged=privileged)
