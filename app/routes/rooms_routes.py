# Copyright (c) 2026 Ashutosh Sinha. All rights reserved. Sūci UI. Proprietary: see LICENSE.
"""Library > Reading Rooms (S14 §4): three panes over a Shelf or a Study Table. Thin, as every console page: the Shelf list, the graph and
the Librarian are each a door of Sūci Server, given the Shelf and the Time Machine's pair; the console never filters, counts, ranks, builds
a prompt or holds a model key, and keeps the thread in the page only.

A room a person may not see is the "Nothing here" page. A server with no Librarian (404 or 501) has no Librarian pane. The answer is drawn
as plain text: its links are the console's own, made from the citations, never from the model's words.
"""
from __future__ import annotations

import uuid
from urllib.parse import quote, urlencode

from fastapi import APIRouter, Form, Request
from fastapi.responses import HTMLResponse

from app.core.backend import BackendError
from app.routes import asof
from app.routes.admin_routes import _gate, _refused
from app.routes.common import not_found, page, templates
from app.routes.search_routes import marked

router = APIRouter(prefix="/rooms")

MAX_QUESTION = 1000                                # the server's limit
EXPIRED = "This form has expired. Please try again."
NO_ANSWER = "The Librarian gave no answer."


def _status(e: BackendError) -> int:
    return e.status if 400 <= e.status < 600 else 502


def _base(shelf_id: str) -> str:
    return "/rooms/" + quote(shelf_id, safe="")


def _path(shelf_id: str, when: asof.Pair, **query) -> str:
    q = urlencode({k: v for k, v in query.items() if v} | when.params)
    return _base(shelf_id) + ("?" + q if q else "")


@router.get("", response_class=HTMLResponse)
def rooms(request: Request, cursor: str = "", validAt: str = "", knownAt: str = ""):
    when = asof.pair(validAt, knownAt)
    who, go = _gate(request, "/rooms" + ("?" + urlencode(when.params) if when.on else ""))
    if go:
        return go
    backend = request.app.state.backend
    try:
        try:
            data = backend.reading_rooms(who, cursor or None) or {}
        except BackendError as e:
            if e.status not in (404, 501):
                raise
            data = backend.shelves(who, None, None, cursor or None) or {}     # no rooms list yet: the Shelves this person sees
    except BackendError as e:
        return not_found(request, who) if e.status == 403 else _refused(request, who, e, "Reading Rooms")
    found = [{**r, "id": r.get("shelfId") or r.get("id")} for r in data.get("rooms", data.get("shelves", []))]
    more = "/rooms?" + urlencode({"cursor": data["cursor"]} | when.params) if data.get("cursor") else None
    return page(request, "rooms.html", who, rooms=found, more=more, asof=when)


def _passage(p: dict) -> dict:
    chunk = p.get("chunk") or p
    return {"cardId": p.get("cardId"), "edition": p.get("edition"), "title": p.get("title"), "heading": chunk.get("heading"),
            "pieces": marked(chunk.get("snippet") or chunk.get("text"), chunk.get("highlights")), "used": p.get("used"),
            "suspect": bool(p.get("injectionSuspect")), "via": [v for v in p.get("via") or [] if isinstance(v, str) and ":" in v]}


def _exchange(question: str, res: dict, when: asof.Pair) -> dict:
    """The server's answer, laid out. Citations are numbered in the order they come."""
    sentences, cites = [], []
    for s in res.get("sentences") or []:
        numbers = []
        for c in s.get("cites") or []:
            cites.append(c)
            numbers.append({**c, "n": len(cites)})
        sentences.append({"text": s.get("text"), "cites": numbers})
    said = None if sentences else (res.get("message") or res.get("refusal") or NO_ANSWER)
    # an answer given as of a time opens its citations at the recorded pair; one given now opens them now
    at = asof.pair(res.get("validAt") or when.valid_at, res.get("knownAt") or when.known_at) if when.on else when
    return {"question": question, "sentences": sentences, "said": said, "passages": [_passage(p) for p in res.get("passages") or []], "at": at}


def _room(request: Request, who, shelf_id: str, when: asof.Pair, cursor: str = "", iri: str = "", member: str = "", card: str = "",
          librarian: bool | None = None, exchange: dict | None = None, question: str = "", notice: str | None = None, status_code: int = 200):
    """The Shelf is read first, every time: one that cannot be seen (any longer) is "Nothing here"."""
    backend = request.app.state.backend
    try:
        s = backend.shelf(who, shelf_id)
    except BackendError as e:
        return not_found(request, who) if e.status in (403, 404) else _refused(request, who, e, "Reading Room")
    members, more = [], None
    try:
        data = backend.shelf_members(who, shelf_id, cursor or None, when.valid_at or None, when.known_at or None) or {}
        members = data.get("members", [])
        if data.get("cursor"):
            more = _path(shelf_id, when, cursor=data["cursor"])
    except BackendError as e:
        if e.status in (403, 404):
            return not_found(request, who)
        notice, status_code = notice or e.detail, _status(e)
    if card and member and not iri:
        # the chosen member's Edition graph: the server names it, on the same door and at the same pair
        try:
            iri = next((e.get("graph") or "" for e in backend.editions(who, member, when.params or None) if e.get("cardId") == card), "")
        except BackendError as e:
            notice = notice or e.detail
        if not iri:
            notice = notice or "This Edition has no graph that can be shown."
    if librarian is None:
        librarian = backend.librarian_there(who, shelf_id)
    links = [{**m, "href": _path(shelf_id, when, cursor=cursor, member=m.get("callNumber"), card=m.get("cardId"))} for m in members]
    return page(request, "room.html", who, status_code=status_code, s=s, members=links, more=more, asof=when, base=_base(shelf_id),
                iri=iri, chosen=card, librarian=librarian, x=exchange, question=question, ask_key=uuid.uuid4().hex,
                graph_base=_path(shelf_id, when), csrf=request.app.state.auth.csrf(who), max_question=MAX_QUESTION, notice=notice)


@router.get("/{shelf_id}", response_class=HTMLResponse)
def room(request: Request, shelf_id: str, cursor: str = "", iri: str = "", member: str = "", card: str = "", validAt: str = "",
         knownAt: str = ""):
    when = asof.pair(validAt, knownAt)
    who, go = _gate(request, _path(shelf_id, when))
    return go or _room(request, who, shelf_id, when, cursor, iri.strip(), member, card)


@router.post("/{shelf_id}/ask", response_class=HTMLResponse)
def ask(request: Request, shelf_id: str, question: str = Form(""), askKey: str = Form(""), validAt: str = Form(""), knownAt: str = Form(""),
        csrf: str = Form("")):
    when = asof.pair(validAt, knownAt)
    who, go = _gate(request, _path(shelf_id, when))
    fragment = request.headers.get("X-Fragment") == "1"
    if go:
        return HTMLResponse("Sign in again.", status_code=401) if fragment else go

    def answered(status_code: int, **kw):
        if not fragment:
            return _room(request, who, shelf_id, when, question=question, status_code=status_code, **kw)
        return templates.TemplateResponse(request, "_librarian_exchange.html",
                                          {"x": kw.get("exchange"), "notice": kw.get("notice"), "base": _base(shelf_id), "asof": when,
                                           "graph_base": _path(shelf_id, when), "csrf": request.app.state.auth.csrf(who)}, status_code=status_code)

    if not request.app.state.auth.csrf_ok(who, csrf):
        return answered(403, notice=EXPIRED)
    question = question.strip()
    if not question:
        return answered(400, notice="Write a question first.")
    if len(question) > MAX_QUESTION:
        return answered(400, notice=f"A question is at most {MAX_QUESTION} characters.")
    body = {"question": question, "askKey": askKey or uuid.uuid4().hex, **when.params}
    try:
        res = request.app.state.backend.ask(who, shelf_id, body) or {}
    except BackendError as e:
        if e.status not in (404, 501):
            return answered(_status(e), notice=e.detail)
        # no such room, or no Librarian: the room's own read says which
        if fragment:
            return HTMLResponse("", status_code=404)
        return _room(request, who, shelf_id, when, librarian=False)
    return answered(200, exchange=_exchange(question, res, when))
