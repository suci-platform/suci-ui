# Copyright (c) 2026 Ashutosh Sinha. All rights reserved. Sūci UI. Proprietary: see LICENSE.
"""DSAR cases, their hits and review tasks, and erasures (S17 §6, §9). Thin: a hit is a place, never words; the words come only from the
ordinary Edition page, where the server checks the reader again. A case's page shows no time taken and no count of Editions read."""
from __future__ import annotations

from urllib.parse import quote

from fastapi import APIRouter, Form, Request
from fastapi.responses import RedirectResponse

from app.core.backend import BackendError
from app.routes.governance import HIDDEN, act, fail, filled, lines, optional, show, view

router = APIRouter(prefix="/governance/privacy")

TICK = "Tick the box to confirm that this destroys the Edition."


def _privacy(request: Request, who, notice=None, status_code=200):
    b = request.app.state.backend
    try:
        cases = optional(lambda: b.gov(who, "GET", ("dsar", "cases"))["cases"])
        erasures = optional(lambda: b.gov(who, "GET", ("erasures",))["erasures"])
    except BackendError as e:
        return fail(request, who, e, "Privacy")
    if cases is None and erasures is None:
        return fail(request, who, BackendError(404, None, ""), "Privacy")
    return view(request, who, "privacy.html", status_code, notice, cases=cases, erasures=erasures)


@router.get("")
def privacy(request: Request):
    return show(request, "/governance/privacy", lambda who: _privacy(request, who))


@router.post("/cases")
def propose_case(request: Request, names: str = Form(""), reason: str = Form(""), csrf: str = Form("")):
    # the subject's names are only sent: a refused form comes back empty
    return act(request, "/governance/privacy", csrf, lambda *a: _privacy(request, *a),
               lambda b, who: b.gov(who, "POST", ("dsar", "cases"), {"names": lines(names), **filled(reason=reason)}))


def _case_path(case_id: str) -> str:
    return "/governance/privacy/cases/" + quote(case_id, safe="")


def _case(request: Request, who, case_id: str, notice=None, status_code=200):
    b = request.app.state.backend
    try:
        case = b.gov(who, "GET", ("dsar", "cases", case_id))
        hits = optional(lambda: b.gov(who, "GET", ("dsar", "cases", case_id, "hits"))["hits"])
    except BackendError as e:
        return fail(request, who, e, "DSAR case")
    included = {h["cardId"]: h for h in hits or [] if h.get("review") == "INCLUDED" and h.get("cardId")}
    return view(request, who, "dsar_case.html", status_code, notice, case=case, hits=hits, included=list(included.values()))


@router.get("/cases/{case_id}")
def case(request: Request, case_id: str):
    return show(request, _case_path(case_id), lambda who: _case(request, who, case_id))


@router.post("/cases/{case_id}/close")
def close_case(request: Request, case_id: str, csrf: str = Form("")):
    return act(request, _case_path(case_id), csrf, lambda *a: _case(request, a[0], case_id, *a[1:]),
               lambda b, who: b.gov(who, "POST", ("dsar", "cases", case_id, "close")))


@router.post("/cases/{case_id}/hits/{hit_id}/review")
def review_hit(request: Request, case_id: str, hit_id: str, review: str = Form(""), task: str = Form(""), csrf: str = Form("")):
    """From the case's page (the officer) or from a dsar.review task's page (its reviewer), which `task` names."""
    here = "/governance/privacy/tasks/" + quote(task, safe="") if task else _case_path(case_id)
    render = (lambda *a: _task(request, a[0], task, *a[1:])) if task else (lambda *a: _case(request, a[0], case_id, *a[1:]))
    return act(request, here, csrf, render,
               lambda b, who: b.gov(who, "POST", ("dsar", "cases", case_id, "hits", hit_id, "review"), {"review": review}))


def _task(request: Request, who, task_id: str, notice=None, status_code=200):
    try:
        t = request.app.state.backend.gov(who, "GET", ("dsar", "tasks", task_id))
    except BackendError as e:
        if e.status in HIDDEN and request.query_params.get("done") and request.method == "GET":
            return RedirectResponse("/tasks", status_code=303)          # the last review closed the task
        return fail(request, who, e, "Review task")
    return view(request, who, "dsar_task.html", status_code, notice, t=t)


@router.get("/tasks/{task_id}")
def task(request: Request, task_id: str):
    return show(request, "/governance/privacy/tasks/" + quote(task_id, safe=""), lambda who: _task(request, who, task_id))


# -------------------------------------------------------------------------------------------------------------------------------- erasures
def _erasure_path(erasure_id: str) -> str:
    return "/governance/privacy/erasures/" + quote(erasure_id, safe="")


@router.post("/erasures")
async def propose_erasure(request: Request):
    """Cards come ticked (from a case's included hits) or typed, one per line."""
    form = await request.form()
    cards = [str(x) for x in form.getlist("card")] + lines(str(form.get("cards", "")))
    body = {**filled(basis=str(form.get("basis", "")), caseId=str(form.get("case", "")), reason=str(form.get("reason", ""))), "cards": cards}
    return act(request, "/governance/privacy", str(form.get("csrf", "")), lambda *a: _privacy(request, *a),
               lambda b, who: b.gov(who, "POST", ("erasures",), body), lambda out: _erasure_path(out["erasureId"]))


def _erasure(request: Request, who, erasure_id: str, notice=None, status_code=200):
    try:
        r = request.app.state.backend.gov(who, "GET", ("erasures", erasure_id))
    except BackendError as e:
        return fail(request, who, e, "Erasure")
    return view(request, who, "erasure.html", status_code, notice, r=r)


@router.get("/erasures/{erasure_id}")
def erasure(request: Request, erasure_id: str):
    return show(request, _erasure_path(erasure_id), lambda who: _erasure(request, who, erasure_id))


@router.post("/erasures/{erasure_id}/approve")
def approve_erasure(request: Request, erasure_id: str, reason: str = Form(""), csrf: str = Form("")):
    return act(request, _erasure_path(erasure_id), csrf, lambda *a: _erasure(request, a[0], erasure_id, *a[1:]),
               lambda b, who: b.gov(who, "POST", ("erasures", erasure_id, "approve"), {"reason": reason}))


@router.post("/erasures/{erasure_id}/editions/{card_id}/destroy")
def destroy_edition(request: Request, erasure_id: str, card_id: str, sure: str = Form(""), csrf: str = Form("")):
    if sure != "yes":
        return show(request, _erasure_path(erasure_id), lambda who: _erasure(request, who, erasure_id, TICK, 400))
    return act(request, _erasure_path(erasure_id), csrf, lambda *a: _erasure(request, a[0], erasure_id, *a[1:]),
               lambda b, who: b.gov(who, "POST", ("erasures", erasure_id, "editions", card_id, "destroy")))
