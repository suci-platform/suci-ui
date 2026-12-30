# Copyright (c) 2026 Ashutosh Sinha. All rights reserved. Sūci UI. Proprietary: see LICENSE.
"""What the governance screens share (S17 §9). The console is thin: Sūci Server decides every right. What the server answers 404 is the
"Nothing here" page (never a refusal), its refusals are its own one sentence, and a sealed reason or note is sent and never drawn back
into a form: it is shown only on the page that asks the server for it."""
from __future__ import annotations

from urllib.parse import urlencode

from fastapi import Request
from fastapi.responses import RedirectResponse

from app.core.backend import BackendError
from app.routes.admin_routes import _gate, _refused
from app.routes.common import not_found, page

EXPIRED = "This form has expired. Please try again."
PROPOSED = "Proposed; a second person approves it on Admin > Approvals."
HIDDEN = (403, 404)


def status_of(e: BackendError) -> int:
    return e.status if 400 <= e.status < 600 else 502


def fail(request: Request, who, e: BackendError, title: str):
    return not_found(request, who) if e.status in HIDDEN else _refused(request, who, e, title)


def optional(call):
    """A part of a page that not every reader has: None when the server says there is nothing there for this person."""
    try:
        return call()
    except BackendError as e:
        if e.status in HIDDEN:
            return None
        raise


def lines(text: str) -> list[str]:
    """One entry per line (a Call Number has commas of its own)."""
    return [x.strip() for x in (text or "").splitlines() if x.strip()]


def filled(**fields) -> dict:
    """The body without what was left empty: the server then answers with its own sentence for a missing value."""
    return {k: v.strip() if isinstance(v, str) else v for k, v in fields.items() if v not in (None, "", [])}


def view(request: Request, who, template: str, status_code: int = 200, notice: str | None = None, **model):
    q = request.query_params
    done = q.get("done", "") if request.method == "GET" else ""
    if not notice and done:
        notice = PROPOSED if done == "proposed" else "Done."
    return page(request, template, who, status_code=status_code, notice=notice, change=q.get("change", "") if done == "proposed" else "",
                csrf=request.app.state.auth.csrf(who), **model)


def show(request: Request, path: str, render):
    """A GET: sign in, then render(who)."""
    who, go = _gate(request, path)
    return go or render(who)


def act(request: Request, path: str, csrf: str, render, call, to: str | None = None):
    """A POST: sign in, check the token, call the server. render(who, notice, status) draws the page again with the refusal; on success a
    redirect to `to` (or `path`), saying whether the change now waits for a second person."""
    who, go = _gate(request, path)
    if go:
        return go
    if not request.app.state.auth.csrf_ok(who, csrf):
        return render(who, EXPIRED, 403)
    try:
        out = call(request.app.state.backend, who)
    except BackendError as e:
        return render(who, "Not found." if e.status == 403 else e.detail, 404 if e.status == 403 else status_of(e))
    proposed = isinstance(out, dict) and out.get("state") == "PROPOSED" and out.get("changeId")
    target = to(out) if callable(to) else to or path
    q = {"done": "proposed", "change": out["changeId"]} if proposed else {"done": "1"}
    return RedirectResponse(target + ("&" if "?" in target else "?") + urlencode(q), status_code=303)
