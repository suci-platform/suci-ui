# Copyright (c) 2026 Ashutosh Sinha. All rights reserved. Sūci UI. Proprietary: see LICENSE.
"""Compliance > Library Exam, read-only: model cards, each card's history and linked exam runs, a run, and its signed report. Thin, as every
console page: Sūci Server decides who may read them (a report needs READ on the whole exam Library); approving a card goes through Admin >
Approvals. What a person may not see is the "Nothing here" page; the server's other sentences are shown as they are.
"""
from __future__ import annotations

from urllib.parse import urlencode

from fastapi import APIRouter, Request
from fastapi.responses import HTMLResponse

from app.core.backend import BackendError
from app.routes.admin_routes import _gate
from app.routes.common import not_found, page

router = APIRouter(prefix="/library-exam")


def _refused(request: Request, who, e: BackendError):
    if e.status == 403:
        return not_found(request, who)
    return page(request, "admin_message.html", who, status_code=e.status if e.status in (404, 503) else 502, title="Library Exam",
                message="Not found." if e.status == 404 else "Sūci Server refused this.", detail=e.detail)


@router.get("", response_class=HTMLResponse)
def cards(request: Request):
    who, go = _gate(request, "/library-exam")
    if go:
        return go
    try:
        found = request.app.state.backend.model_cards(who)
        runs = request.app.state.backend.exam_runs(who)
    except BackendError as e:
        return _refused(request, who, e)
    return page(request, "library_exam.html", who, cards=found, runs=runs)


@router.get("/card", response_class=HTMLResponse)
def card(request: Request, id: str = ""):
    who, go = _gate(request, "/library-exam/card?" + urlencode({"id": id}))
    if go:
        return go
    try:
        one = request.app.state.backend.model_card(who, id)
        history = request.app.state.backend.model_card_versions(who, id)
    except BackendError as e:
        return _refused(request, who, e)
    return page(request, "library_exam_card.html", who, card=one, history=list(reversed(history)))


@router.get("/run", response_class=HTMLResponse)
def run(request: Request, id: str = ""):
    who, go = _gate(request, "/library-exam/run?" + urlencode({"id": id}))
    if go:
        return go
    try:
        one = request.app.state.backend.exam_run(who, id)
    except BackendError as e:
        return _refused(request, who, e)
    return page(request, "library_exam_run.html", who, run=one)


@router.get("/report", response_class=HTMLResponse)
def report(request: Request, id: str = ""):
    who, go = _gate(request, "/library-exam/report?" + urlencode({"id": id}))
    if go:
        return go
    try:
        one = request.app.state.backend.exam_report(who, id)
    except BackendError as e:
        return _refused(request, who, e)
    return page(request, "library_exam_report.html", who, r=one)
