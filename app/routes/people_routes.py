# Copyright (c) 2026 Ashutosh Sinha. All rights reserved. Sūci UI. Proprietary: see LICENSE.
"""Admin > People and groups, My account > Keys, and Admin > Cluster. Thin: Sūci Server decides who may see and change whom (role.assign
over the installation or the principal's Library), keeps only a hash of each key, and refuses the rest.

A new key's secret is drawn once, in the answer to the form that made it, never in an address, and the page is not cached.
"""
from __future__ import annotations

import time
from urllib.parse import urlencode

from fastapi import APIRouter, Form, Request
from fastapi.responses import HTMLResponse, RedirectResponse

from app.core.backend import BackendError
from app.routes.admin_routes import _gate, _refused
from app.routes.common import page

router = APIRouter()

DONE = {"added": "Added.", "deactivated": "Deactivated: their sessions have ended and their keys stopped.", "activated": "Reactivated.",
        "member-added": "Added to the group.", "member-removed": "Removed from the group.", "revoked": "The key is revoked: it stopped at once."}
KINDS = ["USER", "GROUP", "AGENT"]


def _no_store(resp):
    resp.headers["Cache-Control"] = "no-store"
    return resp


# ------------------------------------------------------------------------------------------------------------------------------ people
def _people(request: Request, who, notice: str | None = None, status_code: int = 200, form: dict | None = None):
    q, kind = request.query_params.get("q") or None, request.query_params.get("kind") or None
    try:
        rows = request.app.state.backend.people(who, q, kind if kind in KINDS else None)
    except BackendError as e:
        return _refused(request, who, e, "People and groups")
    return page(request, "admin_people.html", who, status_code=status_code, rows=rows, q=q or "", kind=kind or "", kinds=KINDS,
                csrf=request.app.state.auth.csrf(who), notice=notice or DONE.get(request.query_params.get("done", "")), form=form or {})


@router.get("/admin/people", response_class=HTMLResponse)
def people(request: Request):
    who, go = _gate(request, "/admin/people" + ("?" + request.url.query if request.url.query else ""))
    return go or _people(request, who)


@router.post("/admin/people")
def add(request: Request, principal: str = Form(...), kind: str = Form(...), name: str = Form(...), library: str = Form(""), csrf: str = Form("")):
    who, go = _gate(request, "/admin/people")
    if go:
        return go
    form = {"principal": principal, "kind": kind, "name": name, "library": library}
    if not request.app.state.auth.csrf_ok(who, csrf):
        return _people(request, who, "This form has expired. Please try again.", 403, form)
    try:
        request.app.state.backend.add_person(who, principal.strip(), kind, name.strip(), library.strip() or None)
    except BackendError as e:
        return _people(request, who, e.detail, e.status if 400 <= e.status < 600 else 502, form)
    return RedirectResponse("/admin/people/" + principal.strip() + "?done=added", status_code=303)


def _person(request: Request, who, principal: str, notice: str | None = None, status_code: int = 200, issued: dict | None = None):
    try:
        p = request.app.state.backend.person(who, principal)
    except BackendError as e:
        return _refused(request, who, e, "People and groups")
    resp = page(request, "admin_person.html", who, status_code=status_code, p=p, issued=issued, csrf=request.app.state.auth.csrf(who),
                notice=notice or DONE.get(request.query_params.get("done", "")), self_=(principal == who.user))
    return _no_store(resp) if issued else resp


@router.get("/admin/people/{principal}", response_class=HTMLResponse)
def person(request: Request, principal: str):
    who, go = _gate(request, f"/admin/people/{principal}")
    return go or _person(request, who, principal)


def _act(request: Request, principal: str, csrf: str, action, done: str):
    who, go = _gate(request, f"/admin/people/{principal}")
    if go:
        return go
    if not request.app.state.auth.csrf_ok(who, csrf):
        return _person(request, who, principal, "This form has expired. Please try again.", 403)
    try:
        action(who)
    except BackendError as e:
        return _person(request, who, principal, e.detail, e.status if 400 <= e.status < 600 else 502)
    return RedirectResponse(f"/admin/people/{principal}?done={done}", status_code=303)


@router.post("/admin/people/{principal}/deactivate")
def deactivate(request: Request, principal: str, csrf: str = Form("")):
    return _act(request, principal, csrf, lambda who: request.app.state.backend.set_active(who, principal, False), "deactivated")


@router.post("/admin/people/{principal}/activate")
def activate(request: Request, principal: str, csrf: str = Form("")):
    return _act(request, principal, csrf, lambda who: request.app.state.backend.set_active(who, principal, True), "activated")


@router.post("/admin/people/{group}/members")
def add_member(request: Request, group: str, member: str = Form(...), csrf: str = Form("")):
    return _act(request, group, csrf, lambda who: request.app.state.backend.add_member(who, group, member.strip()), "member-added")


@router.post("/admin/people/{group}/members/{member}/remove")
def remove_member(request: Request, group: str, member: str, csrf: str = Form("")):
    return _act(request, group, csrf, lambda who: request.app.state.backend.remove_member(who, group, member), "member-removed")


def _issue(request: Request, principal: str, label: str, days: str, csrf: str, render):
    who, go = _gate(request, request.url.path)
    if go:
        return go, None
    if not request.app.state.auth.csrf_ok(who, csrf):
        return None, render(who, "This form has expired. Please try again.", 403, None)
    try:
        issued = request.app.state.backend.issue_key(who, principal, label.strip() or None, int(days) if days.strip() else None)
    except ValueError:
        return None, render(who, "Days is a whole number.", 400, None)
    except BackendError as e:
        return None, render(who, e.detail, e.status if 400 <= e.status < 600 else 502, None)
    return None, render(who, None, 201, issued)


@router.post("/admin/people/{principal}/keys")
def issue(request: Request, principal: str, label: str = Form(""), days: str = Form(""), csrf: str = Form("")):
    go, done = _issue(request, principal, label, days, csrf, lambda who, n, s, i: _person(request, who, principal, n, s, i))
    return go or done


@router.post("/admin/people/{principal}/keys/{key_id}/revoke")
def revoke(request: Request, principal: str, key_id: str, csrf: str = Form("")):
    return _act(request, principal, csrf, lambda who: request.app.state.backend.revoke_key(who, principal, key_id), "revoked")


# ------------------------------------------------------------------------------------------------------------------- my account: keys
def _my_keys(request: Request, who, notice=None, status_code=200, issued=None):
    try:
        p = request.app.state.backend.person(who, who.user)
        keys = p.get("keys", [])
    except BackendError:
        keys = None                                 # seeing one's own record needs no role on the server; an older server: no list
    resp = page(request, "account_keys.html", who, status_code=status_code, keys=keys, issued=issued, csrf=request.app.state.auth.csrf(who),
                notice=notice or DONE.get(request.query_params.get("done", "")))
    return _no_store(resp) if issued else resp


@router.get("/account/keys", response_class=HTMLResponse)
def my_keys(request: Request):
    who, go = _gate(request, "/account/keys")
    return go or _my_keys(request, who)


@router.post("/account/keys")
def my_new_key(request: Request, label: str = Form(""), days: str = Form(""), csrf: str = Form("")):
    who, go = _gate(request, "/account/keys")
    if go:
        return go
    go, done = _issue(request, who.user, label, days, csrf, lambda w, n, s, i: _my_keys(request, w, n, s, i))
    return go or done


@router.post("/account/keys/{key_id}/revoke")
def my_revoke(request: Request, key_id: str, csrf: str = Form("")):
    who, go = _gate(request, "/account/keys")
    if go:
        return go
    if not request.app.state.auth.csrf_ok(who, csrf):
        return _my_keys(request, who, "This form has expired. Please try again.", 403)
    try:
        request.app.state.backend.revoke_key(who, who.user, key_id)
    except BackendError as e:
        return _my_keys(request, who, e.detail, e.status if 400 <= e.status < 600 else 502)
    return RedirectResponse("/account/keys?done=revoked", status_code=303)


# ---------------------------------------------------------------------------------------------------------------------------- cluster
@router.get("/admin/cluster", response_class=HTMLResponse)
def cluster(request: Request):
    who, go = _gate(request, "/admin/cluster")
    if go:
        return go
    powers = set(who.powers or ())
    if not powers & {"*", "cluster.operate"}:
        return _refused(request, who, BackendError(403, "SUC-1003", "this needs cluster.operate"), "Cluster")
    status = request.app.state.backend.cluster_status()
    return page(request, "admin_cluster.html", who, status=status, now=time.time())
