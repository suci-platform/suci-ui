# Copyright (c) 2026 Ashutosh Sinha. All rights reserved. Sūci UI. Proprietary: see LICENSE.
"""The Time Machine (S14 §5) and the Edition door. Thin, as every console page: /time-machine only holds the scrubber and carries the chosen
pair into the other screens; an Edition is opened through the server's read door, which checks the reader again, and is shown as plain text
(never as HTML), with a cited quote marked where it is found word for word.

A cited quote is posted, never put in a URL, so it stays out of access logs.
"""
from __future__ import annotations

from urllib.parse import urlencode

from fastapi import APIRouter, Form, Request
from fastapi.responses import HTMLResponse, Response

from app.core import shell_model
from app.core.backend import BackendError
from app.routes import asof
from app.routes.admin_routes import _gate, _refused
from app.routes.common import not_found, page
from app.routes.ripple_routes import KINDS

router = APIRouter()

MAX_SHOWN = 2 * 1024 * 1024                        # the largest text drawn on the page; above it there is only the download


@router.get("/time-machine", response_class=HTMLResponse)
def time_machine(request: Request, validAt: str = "", knownAt: str = ""):
    when = asof.pair(validAt, knownAt)
    who, go = _gate(request, "/time-machine" + ("?" + urlencode(when.params) if when.on else ""))
    return go or page(request, "time_machine.html", who, asof=when)


def _door(request: Request, who, card_id: str, when: asof.Pair):
    """(response, None) from the Edition door, or (None, the page that says why not)."""
    try:
        return request.app.state.backend.edition_content(who, card_id, when.params or None), None
    except BackendError as e:
        if e.status in (403, 404):
            return None, not_found(request, who)
        return None, _refused(request, who, e, "Edition")


def _show(request: Request, who, card_id: str, when: asof.Pair, quote: str = ""):
    r, refused = _door(request, who, card_id, when)
    if refused:
        return refused
    text, pieces = None, None
    if r.headers.get("Content-Type", "").startswith("text/") and len(r.content) <= MAX_SHOWN:
        text = r.content.decode("utf-8", errors="replace")
        at = text.find(quote) if quote else -1
        pieces = (text[:at], quote, text[at + len(quote):]) if at >= 0 else (text, "", "")
    download = f"/editions/{card_id}/content" + ("?" + urlencode(when.params) if when.on else "")
    affected, oversee = [], bool({"*", "ripple.oversee"} & set(who.powers or ()))
    if not when.on:                                 # the ripple is what is affected now
        try:
            affected = request.app.state.backend.affected(who, card_id)
        except BackendError:
            pass                                    # a server without the ripple, or none to show: the Edition alone
    return page(request, "edition.html", who, asof=when, edition=r.headers.get("Suci-Edition") or card_id, pieces=pieces, quote=quote,
                download=download, affected=affected, kinds=KINDS, card_id=card_id, oversee=oversee)


@router.get("/editions/{card_id}", response_class=HTMLResponse)
def edition(request: Request, card_id: str, validAt: str = "", knownAt: str = ""):
    when = asof.pair(validAt, knownAt)
    who, go = _gate(request, f"/editions/{card_id}")
    return go or _show(request, who, card_id, when)


@router.post("/editions/{card_id}", response_class=HTMLResponse)
def cited(request: Request, card_id: str, quote: str = Form(""), validAt: str = Form(""), knownAt: str = Form(""), csrf: str = Form("")):
    who, go = _gate(request, f"/editions/{card_id}")
    if go:
        return go
    if not request.app.state.auth.csrf_ok(who, csrf):
        quote = ""                                  # the page itself still answers as a plain GET would
    return _show(request, who, card_id, asof.pair(validAt, knownAt), quote.replace("\r\n", "\n"))


@router.get("/editions/{card_id}/content")
def content(request: Request, card_id: str, validAt: str = "", knownAt: str = ""):
    who, go = _gate(request, f"/editions/{card_id}")
    if go:
        return go
    r, refused = _door(request, who, card_id, asof.pair(validAt, knownAt))
    if refused:
        return refused
    keep = {k: r.headers[k] for k in ("Content-Disposition",) if k in r.headers}
    keep.setdefault("Content-Disposition", "attachment")
    # S18: an export from a demo installation says so; the bytes are the signed original and are never stamped
    try:
        if (request.app.state.backend.shell(who) or {}).get("demo"):
            keep["X-Suci-Data"] = shell_model.DEMO_LABEL
    except BackendError:
        pass
    return Response(r.content, media_type=r.headers.get("Content-Type", "application/octet-stream"),
                    headers={**keep, "X-Content-Type-Options": "nosniff", "Cache-Control": "no-store"})
