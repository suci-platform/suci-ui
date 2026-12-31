# Copyright (c) 2026 Ashutosh Sinha. All rights reserved. Sūci UI. Proprietary: see LICENSE.
"""Review workflows (S17 §7, §9): the runs a person sees, definitions, bindings, and one run with its approve and reject. The paths are in
app/core/workflow_paths.py."""
from __future__ import annotations

from urllib.parse import quote

from fastapi import APIRouter, Form, Request

from app.core import workflow_paths as paths
from app.core.backend import BackendError
from app.routes.governance import act, fail, lines, optional, show, status_of, view

router = APIRouter(prefix="/governance/workflows")


def _steps(text: str) -> list[dict]:
    """One step per line: a permission, then how many people (1 when not said). The server judges both."""
    out = []
    for line in lines(text):
        permission, _, people = line.partition(" ")
        out.append({"permission": permission, "people": int(people) if people.strip().isdigit() else 1})
    return out


def _page(request: Request, who, notice=None, status_code=200):
    b = request.app.state.backend
    q = request.query_params
    state = q.get("state", "").upper()
    state = state if state in paths.STATES else "OPEN"
    node = q.get("node", "").strip()
    bound = None
    try:
        runs = optional(lambda: b.gov(who, "GET", paths.RUNS, params={"state": state.lower()})["items"])
        items = optional(lambda: b.gov(who, "GET", paths.DEFINITIONS)["items"])
        if node and request.method == "GET":
            try:
                bound = b.gov(who, "GET", paths.BINDINGS, params={"node": node})
            except BackendError as e:
                if e.status != 404:
                    raise
                notice, status_code = e.detail, status_of(e)
    except BackendError as e:
        return fail(request, who, e, "Review workflows")
    if runs is None and items is None:
        return fail(request, who, BackendError(404, None, ""), "Review workflows")
    return view(request, who, "workflows.html", status_code, notice, items=items, runs=runs, state=state, states=paths.STATES,
                node=node, bound=bound)


@router.get("")
def workflows(request: Request):
    return show(request, "/governance/workflows", lambda who: _page(request, who))


@router.post("")
def define(request: Request, code: str = Form(""), steps: str = Form(""), csrf: str = Form("")):
    return act(request, "/governance/workflows", csrf, lambda *a: _page(request, *a),
               lambda b, who: b.gov(who, "POST", paths.DEFINE, {"code": code.strip(), "steps": _steps(steps)}))


@router.post("/bindings")
def bind(request: Request, node: str = Form(""), definition: str = Form(""), reason: str = Form(""), csrf: str = Form("")):
    return act(request, "/governance/workflows", csrf, lambda *a: _page(request, *a),
               lambda b, who: b.gov(who, "POST", paths.BINDINGS, {"node": node.strip(), "definition": definition, "reason": reason}))


def _run_path(run_id: str) -> str:
    return "/governance/workflows/runs/" + quote(run_id, safe="")


def _run(request: Request, who, run_id: str, notice=None, status_code=200):
    try:
        r = request.app.state.backend.gov(who, "GET", paths.run(run_id))
    except BackendError as e:
        return fail(request, who, e, "Review")
    return view(request, who, "workflow_run.html", status_code, notice, r=r, run_id=run_id)


@router.get("/runs/{run_id}")
def run(request: Request, run_id: str):
    return show(request, _run_path(run_id), lambda who: _run(request, who, run_id))


@router.post("/runs/{run_id}/approve")
def approve(request: Request, run_id: str, csrf: str = Form("")):
    return act(request, _run_path(run_id), csrf, lambda *a: _run(request, a[0], run_id, *a[1:]),
               lambda b, who: b.gov(who, "POST", paths.approve(run_id)))


@router.post("/runs/{run_id}/reject")
def reject(request: Request, run_id: str, reason: str = Form(""), csrf: str = Form("")):
    return act(request, _run_path(run_id), csrf, lambda *a: _run(request, a[0], run_id, *a[1:]),
               lambda b, who: b.gov(who, "POST", paths.reject(run_id), {"reason": reason}))
