# Copyright (c) 2026 Ashutosh Sinha. All rights reserved. Sūci UI. Proprietary: see LICENSE.
"""Library > Shelves. Thin, as every console page: Sūci Server decides which Shelves a person sees, which members, who may edit and what
needs a second person; the console draws its answers and posts forms (each with a session-bound token) back.

A Shelf selects and never grants. Nothing is counted: lists are pages with the server's cursor, with no totals and no rule progress. A Shelf a
person may not see is the "Nothing here" page; the server's other refusals are shown as its one sentence.
"""
from __future__ import annotations

from urllib.parse import quote, urlencode

from fastapi import APIRouter, Form, Request
from fastapi.responses import HTMLResponse, RedirectResponse

from app.core.backend import BackendError
from app.routes.admin_routes import _gate, _refused
from app.routes.common import not_found, page

router = APIRouter(prefix="/shelves")

KINDS = {"": "All", "SHELF": "Shelves", "STUDY_TABLE": "Study Tables"}
MODES = ("STATIC", "DYNAMIC", "HYBRID")
EXPIRED = "This form has expired. Please try again."
DONE = {"created": "Created.", "added": "Added.", "removed": "Removed.", "saved": "Saved.", "shared": "Shared.", "revoked": "The share has ended.",
        "proposed": "Sent for approval: a second person decides it under Admin, Approvals.", "retired": "Retired."}
EXAMPLE_RULE = '{"and": [{"under": ["ou=Risk,o=Bank"]}, {"classification": ["INTERNAL"]}]}'


def _status(e: BackendError) -> int:
    return e.status if 400 <= e.status < 600 else 502


def _path(shelf_id: str, **query) -> str:
    q = urlencode({k: v for k, v in query.items() if v})
    return "/shelves/" + quote(shelf_id, safe="") + ("?" + q if q else "")


def _done(shelf_id: str, done: str, **query) -> RedirectResponse:
    return RedirectResponse(_path(shelf_id, done=done, **query), status_code=303)


def _utc(value: str) -> str:
    """A datetime-local field, read as UTC, in the server's ISO-8601 form."""
    value = value.strip()
    if not value or value.endswith("Z"):
        return value
    return value + (":00Z" if len(value) == 16 else "Z")


# ------------------------------------------------------------------------------------------------------------------------------ the list
@router.get("", response_class=HTMLResponse)
def shelves(request: Request, kind: str = "", under: str = "", cursor: str = ""):
    kind, under = (kind if kind in KINDS else ""), under.strip()
    query = urlencode({k: v for k, v in (("kind", kind), ("under", under), ("cursor", cursor)) if v})
    who, go = _gate(request, "/shelves" + ("?" + query if query else ""))
    if go:
        return go
    try:
        data = request.app.state.backend.shelves(who, kind or None, under or None, cursor or None)
    except BackendError as e:
        return not_found(request, who) if e.status in (403, 404) else _refused(request, who, e, "Shelves")
    more = "/shelves?" + urlencode({k: v for k, v in (("kind", kind), ("under", under), ("cursor", data.get("cursor"))) if v}) if data.get("cursor") else None
    return page(request, "shelves.html", who, shelves=data.get("shelves", []), kind=kind, kinds=KINDS, under=under, more=more,
                notice=DONE.get(request.query_params.get("done", "")))


# ------------------------------------------------------------------------------------------------------------------------------ making one
def _new(request: Request, who, form: dict | None = None, notice: str | None = None, status_code: int = 200, **kw):
    form = {"kind": "SHELF", "home": "", "name": "", "description": "", "mode": "STATIC", "rule": "", "days": "", **(form or {})}
    return page(request, "shelf_new.html", who, status_code=status_code, form=form, modes=MODES, example=EXAMPLE_RULE, notice=notice,
                csrf=request.app.state.auth.csrf(who), **kw)


def _try_rule(request: Request, who, rule: str, action: str) -> dict:
    """Validate or preview: {checked} or {preview}, with the server's sentence on refusal."""
    backend = request.app.state.backend
    if not rule.strip():
        return {"notice": "Write a rule first.", "status_code": 400}
    try:
        if action == "validate":
            return {"checked": backend.rule_validate(who, rule)["rule"]}
        return {"preview": backend.rule_preview(who, rule).get("members", [])}
    except BackendError as e:
        return {"notice": e.detail, "status_code": _status(e)}


@router.get("/new", response_class=HTMLResponse)
def new(request: Request, kind: str = "SHELF", home: str = ""):
    who, go = _gate(request, "/shelves/new")
    return go or _new(request, who, {"kind": "STUDY_TABLE" if kind == "STUDY_TABLE" else "SHELF", "home": home})


@router.post("/new", response_class=HTMLResponse)
def create(request: Request, action: str = Form("create"), kind: str = Form("SHELF"), home: str = Form(""), name: str = Form(""),
           description: str = Form(""), mode: str = Form("STATIC"), rule: str = Form(""), days: str = Form(""), csrf: str = Form("")):
    who, go = _gate(request, "/shelves/new")
    if go:
        return go
    form = {"kind": kind, "home": home.strip(), "name": name, "description": description, "mode": mode, "rule": rule, "days": days.strip()}
    if not request.app.state.auth.csrf_ok(who, csrf):
        return _new(request, who, form, EXPIRED, 403)
    if action in ("validate", "preview"):
        return _new(request, who, form, **_try_rule(request, who, rule, action))
    body = {"kind": kind, "home": form["home"] or None, "name": name.strip(), "description": description.strip() or None}
    if kind == "STUDY_TABLE":                               # static, with a lifetime; the server refuses a rule
        if form["days"]:
            try:
                body["days"] = int(form["days"])
            except ValueError:
                return _new(request, who, form, "Days must be a whole number.", 400)
    else:
        body["mode"] = mode
        if mode != "STATIC":
            body["rule"] = rule
    try:
        made = request.app.state.backend.shelf_create(who, body)
    except BackendError as e:
        return _new(request, who, form, e.detail, _status(e))
    return _done(made["id"], "created")


# -------------------------------------------------------------------------------------------------------------- "Add to Study Table"
def _add(request: Request, who, node: str, cursor: str = "", notice: str | None = None, status_code: int = 200):
    try:
        data = request.app.state.backend.shelves(who, "STUDY_TABLE", None, cursor or None)
    except BackendError as e:
        return not_found(request, who) if e.status in (403, 404) else _refused(request, who, e, "Study Tables")
    more = "/shelves/add?" + urlencode({"node": node, "cursor": data["cursor"]}) if data.get("cursor") else None
    return page(request, "shelf_add.html", who, status_code=status_code, node=node, tables=[s for s in data.get("shelves", []) if s.get("editable")],
                more=more, notice=notice, csrf=request.app.state.auth.csrf(who))


@router.get("/add", response_class=HTMLResponse)
def add(request: Request, node: str = "", cursor: str = ""):
    who, go = _gate(request, "/shelves/add?" + urlencode({"node": node}))
    return go or _add(request, who, node, cursor)


@router.post("/add", response_class=HTMLResponse)
def add_to(request: Request, node: str = Form(""), table: str = Form(""), name: str = Form(""), csrf: str = Form("")):
    who, go = _gate(request, "/shelves/add?" + urlencode({"node": node}))
    if go:
        return go
    if not request.app.state.auth.csrf_ok(who, csrf):
        return _add(request, who, node, notice=EXPIRED, status_code=403)
    backend = request.app.state.backend
    if not table and not name.strip():
        return _add(request, who, node, notice="Choose a Study Table, or name a new one.", status_code=400)
    try:
        if not table:
            table = backend.shelf_create(who, {"kind": "STUDY_TABLE", "name": name.strip()})["id"]
        backend.shelf_add_member(who, table, node)
    except BackendError as e:
        return _add(request, who, node, notice=e.detail, status_code=_status(e))
    return _done(table, "added")


# -------------------------------------------------------------------------------------------------------------------------------- one Shelf
def _shelf(request: Request, who, shelf_id: str, tab: str = "members", cursor: str = "", valid_at: str = "", known_at: str = "",
           notice: str | None = None, status_code: int = 200, **kw):
    """The Shelf is read first, every time: one that cannot be seen (any longer) is "Nothing here", whatever was being done to it."""
    backend = request.app.state.backend
    try:
        s = backend.shelf(who, shelf_id)
    except BackendError as e:
        return not_found(request, who) if e.status in (403, 404) else _refused(request, who, e, "Shelf")
    editable = bool(s.get("editable"))
    tabs = {"members": "Members", **({"rule": "Rule", "sharing": "Sharing and settings"} if editable else {}), "graph": "Graph"}
    if s["kind"] == "STUDY_TABLE":
        tabs.pop("rule", None)
    tab = tab if tab in tabs else "members"
    members, more = [], None
    if tab == "members":
        try:
            data = backend.shelf_members(who, shelf_id, cursor or None, _utc(valid_at) or None, _utc(known_at) or None)
            members = data.get("members", [])
            if data.get("cursor"):
                more = _path(shelf_id, cursor=data["cursor"], validAt=valid_at, knownAt=known_at)
        except BackendError as e:
            if e.status in (403, 404):
                return not_found(request, who)
            notice, status_code = e.detail, _status(e)
    kw.setdefault("rule_text", s.get("rule") or "")
    kw.setdefault("rule_mode", s.get("mode"))
    return page(request, "shelf.html", who, status_code=status_code, s=s, tab=tab, tabs=tabs, members=members, more=more, validAt=valid_at,
                knownAt=known_at, base=_path(shelf_id), modes=MODES, example=EXAMPLE_RULE, csrf=request.app.state.auth.csrf(who),
                mine=s.get("owner") == who.user, notice=notice or DONE.get(request.query_params.get("done", "")), **kw)


@router.get("/{shelf_id}", response_class=HTMLResponse)
def shelf(request: Request, shelf_id: str, tab: str = "members", cursor: str = "", validAt: str = "", knownAt: str = ""):
    who, go = _gate(request, _path(shelf_id))
    return go or _shelf(request, who, shelf_id, tab, cursor, validAt, knownAt)


def _post(request: Request, shelf_id: str, tab: str, csrf: str, action):
    """A form on a Shelf: the token, then the server's answer. `action(backend, who)` returns the redirect."""
    who, go = _gate(request, _path(shelf_id))
    if go:
        return go
    if not request.app.state.auth.csrf_ok(who, csrf):
        return _shelf(request, who, shelf_id, tab, notice=EXPIRED, status_code=403)
    try:
        return action(request.app.state.backend, who)
    except BackendError as e:
        return _shelf(request, who, shelf_id, tab, notice=e.detail, status_code=_status(e))


@router.post("/{shelf_id}/members/add", response_class=HTMLResponse)
def member_add(request: Request, shelf_id: str, node: str = Form(""), effect: str = Form("INCLUDE"), pinned: str = Form(""), csrf: str = Form("")):
    def act(backend, who):
        if pinned.strip() and not pinned.strip().isdigit():
            return _shelf(request, who, shelf_id, notice="An Edition number is a whole number.", status_code=400)
        backend.shelf_add_member(who, shelf_id, node.strip(), effect, int(pinned) if pinned.strip() else None)
        return _done(shelf_id, "added")
    return _post(request, shelf_id, "members", csrf, act)


@router.post("/{shelf_id}/members/remove", response_class=HTMLResponse)
def member_remove(request: Request, shelf_id: str, node: str = Form(""), effect: str = Form(""), csrf: str = Form("")):
    def act(backend, who):
        backend.shelf_remove_member(who, shelf_id, node, effect or None)
        return _done(shelf_id, "removed")
    return _post(request, shelf_id, "members", csrf, act)


@router.post("/{shelf_id}/rule", response_class=HTMLResponse)
def rule_form(request: Request, shelf_id: str, action: str = Form("save"), mode: str = Form("DYNAMIC"), rule: str = Form(""),
              etag: str = Form(""), csrf: str = Form("")):
    who, go = _gate(request, _path(shelf_id, tab="rule"))
    if go:
        return go
    typed = {"rule_text": rule, "rule_mode": mode}
    if not request.app.state.auth.csrf_ok(who, csrf):
        return _shelf(request, who, shelf_id, "rule", notice=EXPIRED, status_code=403, **typed)
    if action in ("validate", "preview"):
        return _shelf(request, who, shelf_id, "rule", **typed, **_try_rule(request, who, rule, action))
    body = {"mode": mode, **({"rule": rule} if mode != "STATIC" else {})}
    try:
        request.app.state.backend.shelf_patch(who, shelf_id, body, etag)
    except BackendError as e:
        return _shelf(request, who, shelf_id, "rule", notice=e.detail, status_code=_status(e), **typed)
    return _done(shelf_id, "saved", tab="rule")


@router.post("/{shelf_id}/settings", response_class=HTMLResponse)
def settings(request: Request, shelf_id: str, name: str = Form(""), description: str = Form(""), expiresAt: str = Form(""),
             etag: str = Form(""), csrf: str = Form("")):
    def act(backend, who):
        body = {"name": name.strip(), "description": description.strip(), **({"expiresAt": _utc(expiresAt)} if expiresAt.strip() else {})}
        backend.shelf_patch(who, shelf_id, body, etag)
        return _done(shelf_id, "saved", tab="sharing")
    return _post(request, shelf_id, "sharing", csrf, act)


@router.post("/{shelf_id}/shares", response_class=HTMLResponse)
def share(request: Request, shelf_id: str, principal: str = Form(""), role: str = Form("VIEW"), reason: str = Form(""), csrf: str = Form("")):
    def act(backend, who):
        out = backend.shelf_share(who, shelf_id, principal.strip(), role, reason.strip())
        return _done(shelf_id, "proposed" if out.get("state") == "PROPOSED" else "shared", tab="sharing")
    return _post(request, shelf_id, "sharing", csrf, act)


@router.post("/{shelf_id}/shares/revoke", response_class=HTMLResponse)
def revoke(request: Request, shelf_id: str, principal: str = Form(""), csrf: str = Form("")):
    def act(backend, who):
        if not principal.strip():
            return _shelf(request, who, shelf_id, "sharing", notice="Name whose share to end.", status_code=400)
        backend.shelf_revoke(who, shelf_id, principal.strip())
        return _done(shelf_id, "revoked", tab="sharing")
    return _post(request, shelf_id, "sharing", csrf, act)


@router.post("/{shelf_id}/proposals", response_class=HTMLResponse)
def propose(request: Request, shelf_id: str, action: str = Form(""), home: str = Form(""), reason: str = Form(""), csrf: str = Form("")):
    def act(backend, who):
        backend.shelf_propose(who, shelf_id, action, home.strip(), reason.strip())
        return _done(shelf_id, "proposed", tab="sharing")
    return _post(request, shelf_id, "sharing", csrf, act)


@router.post("/{shelf_id}/retire", response_class=HTMLResponse)
def retire(request: Request, shelf_id: str, confirm: str = Form(""), csrf: str = Form("")):
    def act(backend, who):
        if confirm != "yes":
            return _shelf(request, who, shelf_id, "sharing", notice="Tick the box to retire it.", status_code=400)
        backend.shelf_retire(who, shelf_id)
        return RedirectResponse("/shelves?done=retired", status_code=303)
    return _post(request, shelf_id, "sharing", csrf, act)
