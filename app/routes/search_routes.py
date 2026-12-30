# Copyright (c) 2026 Ashutosh Sinha. All rights reserved. Sūci UI. Proprietary: see LICENSE.
"""Search. Thin, as every console page: Sūci Server finds, orders and scopes the passages to what the person may read; the console posts
the form (with a session-bound token) and draws what comes back, grouped by Edition in the order given. The server's one-sentence errors
are shown as they are. Snippets are text: the marked words are cut out by the server's offsets and drawn as <mark> by the template, and
nothing from a snippet, heading or title is ever treated as HTML.
"""
from __future__ import annotations

from urllib.parse import urlencode

from fastapi import APIRouter, Form, Request
from fastapi.responses import HTMLResponse

from app.core.backend import BackendError
from app.routes import asof
from app.routes.admin_routes import _gate
from app.routes.common import page

router = APIRouter(prefix="/search")

MAX_QUERY = 1000                                   # the server's limit for the query text


def _status(e: BackendError) -> int:
    return e.status if 400 <= e.status < 600 else 502


def marked(snippet: str, highlights) -> list[tuple[str, bool]]:
    """The snippet as (text, marked) pieces. The server counts offsets in UTF-16 units, Python in code points, so the cut goes through UTF-16;
    an offset that is out of range, out of order or splits a character is skipped rather than guessed at."""
    raw = (snippet or "").encode("utf-16-le")
    units, out, at = len(raw) // 2, [], 0

    def text(a: int, b: int) -> str:
        return raw[2 * a:2 * b].decode("utf-16-le", errors="replace")

    for h in highlights or []:
        try:
            a, b = int(h[0]), int(h[1])
        except (TypeError, ValueError, IndexError):
            continue
        if not (at <= a < b <= units):
            continue
        if a > at:
            out.append((text(at, a), False))
        out.append((text(a, b), True))
        at = b
    if at < units:
        out.append((text(at, units), False))
    return out


def groups(hits: list[dict]) -> list[dict]:
    """The hits grouped by Edition, in the order the server gave them (an Edition sits where its first passage was)."""
    order: dict[str, dict] = {}
    for h in hits:
        key = str(h.get("cardId") or h.get("edition"))
        g = order.setdefault(key, {"edition": h.get("edition"), "title": h.get("title"), "volume": h.get("volume"), "volumeName": h.get("volumeName"),
                                   "version": h.get("version"), "cardId": h.get("cardId"), "passages": []})
        ch = h.get("chunk") or {}
        g["passages"].append({"heading": ch.get("heading"), "pieces": marked(ch.get("snippet"), ch.get("highlights")), "ranks": h.get("ranks")})
    return list(order.values())


def _form(request: Request, who, status_code: int = 200, **kw):
    form = {"query": "", "under": "", "validAt": "", "knownAt": "", **kw.pop("form", {})}
    return page(request, "search.html", who, status_code=status_code, csrf=request.app.state.auth.csrf(who), max_query=MAX_QUERY,
                asof=asof.pair(form["validAt"], form["knownAt"]), form=form, **kw)


@router.get("", response_class=HTMLResponse)
def search(request: Request, under: str | None = None, validAt: str = "", knownAt: str = ""):
    when = asof.pair(validAt, knownAt)
    back = urlencode(({"under": under} if under else {}) | when.params)
    who, go = _gate(request, "/search" + ("?" + back if back else ""))
    return go or _form(request, who, form={"under": under or "", "validAt": when.valid_at, "knownAt": when.known_at})


@router.post("", response_class=HTMLResponse)
def run(request: Request, query: str = Form(""), under: str = Form(""), validAt: str = Form(""), knownAt: str = Form(""), csrf: str = Form("")):
    who, go = _gate(request, "/search")
    if go:
        return go
    form = {"query": query, "under": under.strip(), "validAt": asof.utc(validAt), "knownAt": asof.utc(knownAt)}
    if not request.app.state.auth.csrf_ok(who, csrf):
        return _form(request, who, 403, form=form, notice="This form has expired. Please try again.")
    if not query.strip():
        return _form(request, who, 400, form=form, error="Write what to search for first.")
    if len(query) > MAX_QUERY:
        return _form(request, who, 400, form=form, error=f"A search is at most {MAX_QUERY} characters.")
    body = {"query": query, **{k: v for k, v in (("under", form["under"]), ("validAt", form["validAt"]), ("knownAt", form["knownAt"])) if v}}
    try:
        res = request.app.state.backend.search(who, body) or {}
    except BackendError as e:
        return _form(request, who, _status(e), form=form, error=e.detail)
    return _form(request, who, form=form, done=True, found=groups(res.get("hits", [])), truncated=bool(res.get("truncated")),
                 validAt=res.get("validAt"), knownAt=res.get("knownAt"))
