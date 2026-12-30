# Copyright (c) 2026 Ashutosh Sinha. All rights reserved. Sūci UI. Proprietary: see LICENSE.
"""The Semantic Diff and the Impact Ripple (S16 §5). Thin, as every console page: Sūci Server pairs the Editions, decides who owns what
and what each reader may see; the console draws its answers and posts forms (each with a session-bound token) back.

Only what the server returns is shown: no counts or totals of the console's own, so nothing hidden is hinted at. What a person may not see
is the "Nothing here" page, the same as what does not exist.
"""
from __future__ import annotations

from urllib.parse import quote, urlencode

from fastapi import APIRouter, Form, Request
from fastapi.responses import HTMLResponse, RedirectResponse

from app.core import workflow_paths
from app.core.backend import BackendError
from app.routes.admin_routes import _gate, _refused
from app.routes.common import not_found, page
from app.routes.governance import optional

router = APIRouter()

KINDS = {"ripple.quote": "Quotes a changed figure", "ripple.citation": "Cites a changed document", "ripple.pin": "Pinned to an earlier Edition",
         "review.step": "Review before publication", "disposition.review": "Retention is due", "hold.notice": "Legal hold notice",
         "dsar.review": "Data subject review", "breakglass.review": "Break-glass to review", "crossing.review": "Crossing to review"}
STATES = {"open": "Open", "done": "Done", "dismissed": "Dismissed"}
SECTIONS = (("NUMBERS", "Numbers"), ("TRIPLES", "Statements"), ("TEXT", "Text"))
EXPIRED = "This form has expired. Please try again."
# the S17 kinds that are worked on a screen of their own (the server's sentence still names the task)
DOORS = {"disposition.review": "/governance/disposition", "hold.notice": "/governance/holds/notices",
         "breakglass.review": "/governance/break-glass", "crossing.review": "/governance/walls/crossings"}


def door(t: dict) -> str | None:
    """Where a task of an S17 kind is done, or None (a ripple task is done on its own page)."""
    kind = t.get("kind")
    if kind == "dsar.review":
        return "/governance/privacy/tasks/" + quote(str(t.get("taskId")), safe="")
    if kind == "review.step":
        run = t.get(workflow_paths.TASK_RUN_FIELD)
        return "/governance/workflows/runs/" + quote(str(run), safe="") if run else None
    return DOORS.get(kind)


def _status(e: BackendError) -> int:
    return e.status if 400 <= e.status < 600 else 502


# ------------------------------------------------------------------------------------------------------------------------------------ diff
def short(iri) -> str:
    """The last part of an IRI, for reading; the whole one stays in the title."""
    s = str(iri or "")
    return s.rstrip("/#").rsplit("#", 1)[-1].rsplit("/", 1)[-1] or s


def value_words(f: dict) -> str:
    """A fact's value as the server gave it: no conversion and no rounding."""
    def num(x):
        return format(x, "f").rstrip("0").rstrip(".") if isinstance(x, float) else str(x)
    if f.get("value") is not None:
        v = num(f["value"])
        if f.get("valueHi") is not None:
            v += " to " + num(f["valueHi"])
    else:
        v = str(f.get("valueDate") or f.get("date") or "")
    op = f.get("op")
    words = [op if op and op not in ("=", "EQ") else "", f.get("currency") or "", v, f.get("unit") or ""]
    out = " ".join(w for w in words if w)
    return out + (f" as of {f['asOf']}" if f.get("asOf") else "")


@router.get("/diff", response_class=HTMLResponse)
def diff(request: Request, volume: str = "", cursor: str = ""):
    frm, to = request.query_params.get("from", "").strip(), request.query_params.get("to", "").strip()
    volume = volume.strip()
    query = {k: v for k, v in (("volume", volume), ("from", frm), ("to", to), ("cursor", cursor)) if v}
    here = "/diff" + ("?" + urlencode(query) if query else "")
    who, go = _gate(request, here)
    if go:
        return go
    ctx = {"volume": volume, "frm": frm, "to": to, "cursor": cursor, "here": here, "d": None, "sections": SECTIONS,
           "short": short, "value_words": value_words}
    if not (volume and frm and to):
        return page(request, "diff.html", who, **ctx)
    try:
        d = request.app.state.backend.edition_diff(who, volume, frm, to, cursor or None)
    except BackendError as e:
        if e.status in (403, 404):
            return not_found(request, who)
        return page(request, "diff.html", who, status_code=_status(e), error=e.detail, **ctx)
    more = "/diff?" + urlencode({**query, "cursor": d["nextCursor"]}) if d.get("nextCursor") else None
    return page(request, "diff.html", who, status_code=202 if d.get("state") == "PENDING" else 200, **{**ctx, "d": d, "more": more})


# ----------------------------------------------------------------------------------------------------------------------------------- tasks
def _notices(request: Request, who) -> list:
    """The stale-answer notices, drawn as they were (NEW stays NEW on this view) and then marked seen."""
    backend = request.app.state.backend
    try:
        found = backend.notices(who)
    except BackendError:
        return []
    for n in found:
        if n.get("state") == "NEW":
            try:
                backend.notice_seen(who, n["answerId"])
            except BackendError:
                pass                                # it stays NEW and is marked at the next visit
    return found


@router.get("/tasks", response_class=HTMLResponse)
def tasks(request: Request, state: str = "open"):
    state = state if state in STATES else "open"
    who, go = _gate(request, "/tasks" + ("?state=" + state if state != "open" else ""))
    if go:
        return go
    try:
        rows = request.app.state.backend.tasks(who, state)
    except BackendError as e:
        return not_found(request, who) if e.status in (403, 404) else _refused(request, who, e, "Tasks")
    return page(request, "tasks.html", who, rows=rows, state=state, states=STATES, kinds=KINDS, door=door, notices=_notices(request, who))


def _task(request: Request, who, task_id: str, notice: str | None = None, status_code: int = 200, note: str = ""):
    try:
        t = request.app.state.backend.task(who, task_id)
    except BackendError as e:
        return not_found(request, who) if e.status in (403, 404) else _refused(request, who, e, "Task")
    return page(request, "task.html", who, status_code=status_code, t=t, kinds=KINDS, notice=notice, note=note, value_words=value_words, door=door(t),
                csrf=request.app.state.auth.csrf(who))


@router.get("/tasks/{task_id}", response_class=HTMLResponse)
def task(request: Request, task_id: str, done: str = ""):
    who, go = _gate(request, f"/tasks/{quote(task_id, safe='')}")
    return go or _task(request, who, task_id, "Closed." if done else None)


@router.post("/tasks/{task_id}/close")
def close(request: Request, task_id: str, state: str = Form(""), note: str = Form(""), csrf: str = Form("")):
    who, go = _gate(request, f"/tasks/{quote(task_id, safe='')}")
    if go:
        return go
    if not request.app.state.auth.csrf_ok(who, csrf):
        return _task(request, who, task_id, EXPIRED, 403, note)
    try:
        request.app.state.backend.close_task(who, task_id, state, note.strip())
    except BackendError as e:
        if e.status == 404:
            return not_found(request, who)
        return _task(request, who, task_id, e.detail, _status(e), note)
    return RedirectResponse(f"/tasks/{quote(task_id, safe='')}?done=1", status_code=303)


# ------------------------------------------------------------------------------------------------------------------------- ripple and owner
@router.get("/ripples/{card_id}", response_class=HTMLResponse)
def ripple(request: Request, card_id: str):
    who, go = _gate(request, f"/ripples/{quote(card_id, safe='')}")
    if go:
        return go
    try:
        run = request.app.state.backend.ripple_run(who, card_id)
        grants = optional(lambda: request.app.state.backend.gov(who, "GET", ("break-glass", "unreviewed"))["items"])
        crossings = optional(lambda: request.app.state.backend.gov(who, "GET", ("walls", "crossings", "unreviewed"))["items"])
    except BackendError as e:
        return not_found(request, who) if e.status in (403, 404) else _refused(request, who, e, "Ripple")
    return page(request, "ripple.html", who, run=run, grants=grants, crossings=crossings)


def _owner(request: Request, who, volume_id: str, notice: str | None = None, status_code: int = 200, form: dict | None = None):
    try:
        owner = request.app.state.backend.volume_owner(who, volume_id)
    except BackendError as e:
        return not_found(request, who) if e.status in (403, 404) else _refused(request, who, e, "Owner")
    return page(request, "volume_owner.html", who, status_code=status_code, owner=owner, volume_id=volume_id, notice=notice,
                form=form or {}, csrf=request.app.state.auth.csrf(who))


@router.get("/volumes/{volume_id}/owner", response_class=HTMLResponse)
def volume_owner(request: Request, volume_id: str, done: str = ""):
    who, go = _gate(request, f"/volumes/{quote(volume_id, safe='')}/owner")
    return go or _owner(request, who, volume_id, "Saved." if done else None)


@router.post("/volumes/{volume_id}/owner")
def set_volume_owner(request: Request, volume_id: str, kind: str = Form(""), name: str = Form(""), csrf: str = Form("")):
    here = f"/volumes/{quote(volume_id, safe='')}/owner"
    who, go = _gate(request, here)
    if go:
        return go
    form = {"kind": kind, "name": name}
    if not request.app.state.auth.csrf_ok(who, csrf):
        return _owner(request, who, volume_id, EXPIRED, 403, form)
    if kind not in ("person", "group", "curators") or (kind != "curators" and not name.strip()):
        return _owner(request, who, volume_id, "Name a person or a group, or choose the curators.", 400, form)
    try:
        request.app.state.backend.set_volume_owner(who, volume_id, {} if kind == "curators" else {kind: name.strip()})
    except BackendError as e:
        if e.status == 404:
            return not_found(request, who)
        return _owner(request, who, volume_id, e.detail, _status(e), form)
    return RedirectResponse(here + "?done=1", status_code=303)
