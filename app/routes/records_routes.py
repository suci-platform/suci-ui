# Copyright (c) 2026 Ashutosh Sinha. All rights reserved. Sūci UI. Proprietary: see LICENSE.
"""Legal holds, retention, disposition and certificates of destruction (S17 §3 to §5, §9). Thin: the server judges every hold, right and
"three different people"; the console draws its answers and posts forms. A destruction asks the person to tick a box first."""
from __future__ import annotations

import json
from urllib.parse import quote

from fastapi import APIRouter, Form, Request
from fastapi.responses import Response

from app.core.backend import BackendError
from app.routes.admin_routes import _gate
from app.routes.exports import export_headers
from app.routes.governance import act, fail, filled, lines, optional, show, status_of, view

router = APIRouter(prefix="/governance")

SCOPES = {"NODE": "node", "VOLUME": "node", "CARD": "card", "CUSTODIAN": "person"}
STATES = ("DUE", "HELD", "APPROVED", "KEPT", "DESTROYED", "FAILED")
TICK = "Tick the box to confirm that this destroys the Edition."


def _scope(kind: str, value: str) -> dict:
    return {"kind": kind, **filled(**{SCOPES.get(kind, "node"): value})}


# ----------------------------------------------------------------------------------------------------------------------------------- holds
def _holds(request: Request, who, notice=None, status_code=200):
    try:
        matters = request.app.state.backend.gov(who, "GET", ("holds",))["items"]
    except BackendError as e:
        return fail(request, who, e, "Legal holds")
    return view(request, who, "holds.html", status_code, notice, matters=matters, kinds=SCOPES)


@router.get("/holds")
def holds(request: Request):
    return show(request, "/governance/holds", lambda who: _holds(request, who))


@router.post("/holds")
def open_matter(request: Request, code: str = Form(""), title: str = Form(""), kind: str = Form("NODE"), value: str = Form(""),
                custodians: str = Form(""), csrf: str = Form("")):
    body = {**filled(code=code, title=title, custodians=lines(custodians)), "scopes": [_scope(kind, value)] if value.strip() else []}
    return act(request, "/governance/holds", csrf, lambda *a: _holds(request, *a), lambda b, who: b.gov(who, "POST", ("holds",), body),
               lambda out: "/governance/holds/" + quote(out["matterId"], safe=""))


def _notices(request: Request, who, notice=None, status_code=200):
    try:
        items = request.app.state.backend.gov(who, "GET", ("holds", "notices"))["items"]
    except BackendError as e:
        return fail(request, who, e, "Hold notices")
    return view(request, who, "hold_notices.html", status_code, notice, items=items)


@router.get("/holds/notices")          # before /holds/{matter_id}; open to anyone: a custodian needs no right to read their own
def notices(request: Request):
    return show(request, "/governance/holds/notices", lambda who: _notices(request, who))


@router.post("/holds/{matter_id}/acknowledge")
def acknowledge(request: Request, matter_id: str, csrf: str = Form("")):
    return act(request, "/governance/holds/notices", csrf, lambda *a: _notices(request, *a),
               lambda b, who: b.gov(who, "POST", ("holds", matter_id, "acknowledge")))


def _matter(request: Request, who, matter_id: str, notice=None, status_code=200):
    b = request.app.state.backend
    try:
        matter = b.gov(who, "GET", ("holds", matter_id))
        custodians = optional(lambda: b.gov(who, "GET", ("holds", matter_id, "custodians"))["items"])
        title = None
        if request.query_params.get("title") and request.method == "GET":
            title = b.gov(who, "GET", ("holds", matter_id, "title")).get("title")
    except BackendError as e:
        return fail(request, who, e, "Matter")
    return view(request, who, "hold.html", status_code, notice, m=matter, custodians=custodians, title=title, kinds=SCOPES)


def _matter_path(matter_id: str) -> str:
    return "/governance/holds/" + quote(matter_id, safe="")


@router.get("/holds/{matter_id}")
def matter(request: Request, matter_id: str):
    return show(request, _matter_path(matter_id), lambda who: _matter(request, who, matter_id))


@router.post("/holds/{matter_id}/scopes")
def add_scope(request: Request, matter_id: str, kind: str = Form("NODE"), value: str = Form(""), csrf: str = Form("")):
    return act(request, _matter_path(matter_id), csrf, lambda *a: _matter(request, a[0], matter_id, *a[1:]),
               lambda b, who: b.gov(who, "POST", ("holds", matter_id, "scopes"), _scope(kind, value)))


@router.post("/holds/{matter_id}/release")
def release(request: Request, matter_id: str, reason: str = Form(""), csrf: str = Form("")):
    return act(request, _matter_path(matter_id), csrf, lambda *a: _matter(request, a[0], matter_id, *a[1:]),
               lambda b, who: b.gov(who, "POST", ("holds", matter_id, "release"), {"reason": reason}))


# ------------------------------------------------------------------------------------------------------------------------------- retention
def _retention(request: Request, who, notice=None, status_code=200):
    b = request.app.state.backend
    volume = request.query_params.get("volume", "").strip()
    try:
        schedules = optional(lambda: b.gov(who, "GET", ("retention", "schedules"))["items"])
        bindings = optional(lambda: b.gov(who, "GET", ("retention", "bindings"))["items"])
        events = optional(lambda: b.gov(who, "GET", ("retention", "events"), params={"volume": volume})["items"]) if volume else None
    except BackendError as e:
        return fail(request, who, e, "Retention")
    if schedules is None and bindings is None and events is None:
        return fail(request, who, BackendError(404, None, ""), "Retention")
    if volume and events is None and not notice:
        notice, status_code = "There is no such Volume.", 404
    return view(request, who, "retention.html", status_code, notice, schedules=schedules, bindings=bindings, events=events, volume=volume)


@router.get("/retention")
def retention(request: Request):
    return show(request, "/governance/retention", lambda who: _retention(request, who))


def _retention_post(request: Request, csrf: str, what: str, body: dict, to: str | None = None):
    return act(request, "/governance/retention", csrf, lambda *a: _retention(request, *a),
               lambda b, who: b.gov(who, "POST", ("retention", what), body), to)


@router.post("/retention/schedules")
def schedule(request: Request, schedule: str = Form(""), code: str = Form(""), record_class: str = Form(""), period: str = Form(""),
             trigger: str = Form(""), event_concept: str = Form(""), action: str = Form(""), citation: str = Form(""),
             reason: str = Form(""), csrf: str = Form("")):
    return _retention_post(request, csrf, "schedules", filled(schedule=schedule, code=code, recordClass=record_class, period=period,
                           trigger=trigger, eventConcept=event_concept, action=action, citation=citation, reason=reason))


@router.post("/retention/bindings")
def binding(request: Request, node: str = Form(""), schedule: str = Form(""), reason: str = Form(""), csrf: str = Form("")):
    return _retention_post(request, csrf, "bindings", filled(node=node, schedule=schedule, reason=reason))


@router.post("/retention/events")
def event(request: Request, volume: str = Form(""), concept: str = Form(""), occurred_on: str = Form(""), csrf: str = Form("")):
    return _retention_post(request, csrf, "events", filled(volume=volume, concept=concept, occurredOn=occurred_on),
                           "/governance/retention?volume=" + quote(volume.strip(), safe=""))


# ----------------------------------------------------------------------------------------------------------------------------- disposition
@router.get("/disposition")
def disposition(request: Request, state: str = ""):
    def render(who):
        chosen = state if state in STATES else ""
        try:
            items = request.app.state.backend.gov(who, "GET", ("dispositions",), params={"state": chosen} if chosen else None)["items"]
        except BackendError as e:
            return fail(request, who, e, "Disposition")
        return view(request, who, "disposition.html", items=items, state=chosen, states=STATES)
    return show(request, "/governance/disposition", render)


def _item(request: Request, who, item_id: str, notice=None, status_code=200):
    try:
        item = request.app.state.backend.gov(who, "GET", ("dispositions", item_id))
    except BackendError as e:
        return fail(request, who, e, "Disposition")
    return view(request, who, "disposition_item.html", status_code, notice, i=item)


def _item_path(item_id: str) -> str:
    return "/governance/disposition/" + quote(item_id, safe="")


def _item_post(request: Request, item_id: str, csrf: str, step: str, body: dict | None):
    return act(request, _item_path(item_id), csrf, lambda *a: _item(request, a[0], item_id, *a[1:]),
               lambda b, who: b.gov(who, "POST", ("dispositions", item_id, step), body))


@router.get("/disposition/{item_id}")
def item(request: Request, item_id: str):
    return show(request, _item_path(item_id), lambda who: _item(request, who, item_id))


@router.post("/disposition/{item_id}/decide")
def decide(request: Request, item_id: str, decision: str = Form(""), keep_until: str = Form(""), reason: str = Form(""),
           csrf: str = Form("")):
    return _item_post(request, item_id, csrf, "decide", filled(decision=decision, keepUntil=keep_until, reason=reason))


@router.post("/disposition/{item_id}/approve")
def approve(request: Request, item_id: str, reason: str = Form(""), csrf: str = Form("")):
    return _item_post(request, item_id, csrf, "approve", {"reason": reason})


@router.post("/disposition/{item_id}/destroy")
def destroy(request: Request, item_id: str, sure: str = Form(""), csrf: str = Form("")):
    if sure != "yes":
        return show(request, _item_path(item_id), lambda who: _item(request, who, item_id, TICK, 400))
    return _item_post(request, item_id, csrf, "destroy", None)


# ---------------------------------------------------------------------------------------------------------------------------- certificates
@router.get("/certificates/{certificate_id}")
def certificate(request: Request, certificate_id: str, download: str = ""):
    path = "/governance/certificates/" + quote(certificate_id, safe="")
    who, go = _gate(request, path)
    if go:
        return go
    try:
        c = request.app.state.backend.gov(who, "GET", ("certificates", certificate_id))
    except BackendError as e:
        return fail(request, who, e, "Certificate") if e.status < 500 else view(request, who, "admin_message.html", status_of(e),
                                                                                  title="Certificate", message=e.detail, detail=None)
    if download:          # the server's own JSON, as `suci-admin certificate verify FILE` reads it
        return Response(json.dumps(c, ensure_ascii=False), media_type="application/json",
                        headers=export_headers(request, who, {"Content-Disposition": 'attachment; filename="certificate.json"'}))
    return view(request, who, "certificate.html", c=c, path=path)
