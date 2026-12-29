# Copyright (c) 2026 Ashutosh Sinha. All rights reserved. Sūci UI. Proprietary: see LICENSE.
"""Admin > Approvals (maker-checker). Thin, as every console page: whatever grants or widens access needs a second person. Sūci Server
decides who may approve, reject or withdraw a change and says so in its `you` flags; the console draws the waiting and own changes and the
diff, and posts forms (each with a session-bound token) back. Each action goes through a confirm page, and the server's one-sentence
refusals (including 409 STALE) are shown as they are. The diff is untrusted JSON and is always shown as escaped text.
"""
from __future__ import annotations

import json
from urllib.parse import urlencode

from fastapi import APIRouter, Form, Request
from fastapi.responses import HTMLResponse, RedirectResponse

from app.core.backend import BackendError
from app.routes.admin_routes import _gate, _refused
from app.routes.common import page

router = APIRouter(prefix="/admin/approvals")

MIN_REASON = 10
DONE = {"approved": "Approved and applied.", "rejected": "Rejected.", "withdrawn": "Withdrawn."}
ACTIONS = {"approve": "Approve", "reject": "Reject", "withdraw": "Withdraw"}
TABS = {"waiting": "Waiting", "mine": "Mine"}


def _status(e: BackendError) -> int:
    return e.status if 400 <= e.status < 600 else 502


def _path(change_id: str) -> str:
    return "/admin/approvals/change?" + urlencode({"id": change_id})


@router.get("", response_class=HTMLResponse)
def approvals(request: Request, tab: str = "waiting"):
    tab = tab if tab in TABS else "waiting"
    who, go = _gate(request, "/admin/approvals" + ("?tab=mine" if tab == "mine" else ""))
    if go:
        return go
    try:
        data = request.app.state.backend.changes(who, mine=True) if tab == "mine" else request.app.state.backend.changes(who, state="PROPOSED")
    except BackendError as e:
        return _refused(request, who, e, "Approvals")
    return page(request, "approvals.html", who, tab=tab, tabs=TABS, changes=(data or {}).get("changes", []), notice=DONE.get(request.query_params.get("done", "")))


def _model_card(request: Request, who, kind: str, after) -> tuple[dict | None, str | None]:
    """For a model.card change, the card it names (found by model and SHA-256) with its exam runs, so the approver sees what they approve."""
    if not kind.startswith("model.card.") or not isinstance(after, dict) or not after.get("model"):
        return None, None
    backend = request.app.state.backend
    try:
        found = next((x for x in backend.model_cards(who, str(after["model"])) if x.get("cardSha256") == after.get("cardSha256")), None)
        return (backend.model_card(who, found["cardId"]), None) if found else (None, None)
    except BackendError as e:
        return None, None if e.status == 403 else e.detail


def _change(request: Request, who, change_id: str, notice: str | None = None, status_code: int = 200):
    try:
        c = request.app.state.backend.change(who, change_id)
    except BackendError as e:
        return _refused(request, who, e, "Change")
    diff = c.get("diff") or {}
    card, card_note = _model_card(request, who, c.get("kind") or "", diff.get("after"))
    fmt = lambda v: json.dumps(v, indent=2, sort_keys=True, ensure_ascii=False) if v is not None else ""
    return page(request, "approvals_change.html", who, status_code=status_code, card=card, card_note=card_note, c=c, you=c.get("you") or {}, before=fmt(diff.get("before")),
                after=fmt(diff.get("after")), csrf=request.app.state.auth.csrf(who), min_reason=MIN_REASON, notice=notice or DONE.get(request.query_params.get("done", "")))


@router.get("/change", response_class=HTMLResponse)
def change(request: Request, id: str = ""):
    who, go = _gate(request, _path(id))
    return go or _change(request, who, id)


def _checked(request, who, id, action, text, csrf):
    """The shared checks of both steps: the token, the action and the reason; returns (text, refusal page)."""
    if not request.app.state.auth.csrf_ok(who, csrf):
        return None, _change(request, who, id, "This form has expired. Please try again.", 403)
    if action not in ACTIONS:
        return None, _change(request, who, id, "Choose what to do first.", 400)
    text = text.strip()
    if action == "reject" and len(text) < MIN_REASON:
        return None, _change(request, who, id, f"Give a reason of at least {MIN_REASON} characters.", 400)
    return text, None


@router.post("/confirm", response_class=HTMLResponse)
def confirm(request: Request, id: str = Form(...), action: str = Form(...), text: str = Form(""), csrf: str = Form("")):
    """The first step checks the form and shows the confirm page; nothing changes yet."""
    who, go = _gate(request, _path(id))
    if go:
        return go
    text, refusal = _checked(request, who, id, action, text, csrf)
    if refusal is not None:
        return refusal
    return page(request, "approvals_confirm.html", who, id=id, action=action, label=ACTIONS[action], text=text, csrf=request.app.state.auth.csrf(who))


@router.post("/act")
def act(request: Request, id: str = Form(...), action: str = Form(...), text: str = Form(""), csrf: str = Form("")):
    who, go = _gate(request, _path(id))
    if go:
        return go
    text, refusal = _checked(request, who, id, action, text, csrf)
    if refusal is not None:
        return refusal
    body = {"approve": {"note": text} if text else None, "reject": {"reason": text}, "withdraw": None}[action]
    try:
        request.app.state.backend.change_act(who, id, action, body)
    except BackendError as e:
        return _change(request, who, id, e.detail, _status(e))
    return RedirectResponse(_path(id) + "&done=" + {"approve": "approved", "reject": "rejected", "withdraw": "withdrawn"}[action], status_code=303)
