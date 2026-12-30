# Copyright (c) 2026 Ashutosh Sinha. All rights reserved. Sūci UI. Proprietary: see LICENSE.
"""Hosted embedding (S15 §6): Admin > Search models, Admin > Embedding policies and the Search status page. Thin, as every console page:
Sūci Server decides who may see and change what, what a second person must approve and what each sentence says; the console draws its
answers and posts forms (each with a session-bound token) back. Proposals are approved on the Approvals page.
"""
from __future__ import annotations

import json
from urllib.parse import urlencode

from fastapi import APIRouter, Form, Request
from fastapi.responses import HTMLResponse, RedirectResponse

from app.core.backend import BackendError
from app.routes.admin_routes import _gate, _refused
from app.routes.common import not_found, page

router = APIRouter()

MODELS = "/admin/search/models"
POLICIES = "/admin/embed-policies"
RESIDENCIES = ("local", "bank-cloud", "external")
EXPIRED = "This form has expired. Please try again."
DONE = {"proposed": "Proposed. A second person approves it before it takes effect.",
        "applied": "Narrowed. It applies at once; vectors already made are kept."}


def _status(e: BackendError) -> int:
    return e.status if 400 <= e.status < 600 else 502


def _done(path: str, done: str, answer: dict | None = None, **extra) -> RedirectResponse:
    change = (answer or {}).get("changeId")
    q = {**extra, "done": done, **({"change": change} if change else {})}
    return RedirectResponse(path + "?" + urlencode(q), status_code=303)


# ---------------------------------------------------------------------------------------------------------------------- search models
def _models(request: Request, who, notice: str | None = None, status_code: int = 200, form: dict | None = None):
    try:
        models = request.app.state.backend.search_models(who)
    except BackendError as e:
        return _refused(request, who, e, "Search models")
    q = request.query_params
    return page(request, "admin_models.html", who, status_code=status_code, models=models, csrf=request.app.state.auth.csrf(who),
                notice=notice or DONE.get(q.get("done", "")), change=q.get("change"), form=form or {})


@router.get(MODELS, response_class=HTMLResponse)
def models(request: Request):
    who, go = _gate(request, MODELS)
    return go or _models(request, who)


def _checked(request: Request, csrf: str):
    """(who, None), or (who, the page that says why not)."""
    who, go = _gate(request, MODELS)
    if go:
        return who, go
    if not request.app.state.auth.csrf_ok(who, csrf):
        return who, _models(request, who, EXPIRED, 403)
    return who, None


@router.post(MODELS)
def propose(request: Request, modelId: str = Form(""), kind: str = Form("file"), sha256: str = Form(""), dimensions: str = Form(""),
            identity: str = Form(""), licence: str = Form(""), reason: str = Form(""), csrf: str = Form("")):
    who, stop = _checked(request, csrf)
    if stop:
        return stop
    form = {"modelId": modelId, "kind": kind, "sha256": sha256, "dimensions": dimensions, "identity": identity, "licence": licence, "reason": reason}
    body = {k: v.strip() for k, v in (("modelId", modelId), ("kind", kind), ("licence", licence), ("reason", reason)) if v.strip()}
    if kind == "hosted":
        try:
            body["identity"] = json.loads(identity)
        except ValueError:
            return _models(request, who, "Write the hosted model's identity as a JSON object.", 400, form)
    else:
        body["sha256"] = sha256.strip()
        if dimensions.strip().isdecimal():                  # anything else is left out, and the server says what dimensions may be
            body["dimensions"] = int(dimensions)
    try:
        answer = request.app.state.backend.propose_model(who, body)
    except BackendError as e:
        return _models(request, who, e.detail, _status(e), form)
    return _done(MODELS, "proposed", answer)


@router.post(MODELS + "/use")
def use(request: Request, modelId: str = Form(...), reason: str = Form(""), csrf: str = Form("")):
    who, stop = _checked(request, csrf)
    if stop:
        return stop
    try:
        answer = request.app.state.backend.use_model(who, modelId, reason.strip() or None)
    except BackendError as e:
        return _models(request, who, e.detail, _status(e))
    return _done(MODELS, "proposed", answer)


@router.post(MODELS + "/drop-confirm", response_class=HTMLResponse)
def drop_confirm(request: Request, modelId: str = Form(...), csrf: str = Form("")):
    """The first step only asks; nothing is deleted yet."""
    who, stop = _checked(request, csrf)
    return stop or page(request, "admin_models_drop.html", who, model=modelId, csrf=request.app.state.auth.csrf(who))


@router.post(MODELS + "/drop")
def drop(request: Request, modelId: str = Form(...), csrf: str = Form("")):
    who, stop = _checked(request, csrf)
    if stop:
        return stop
    try:
        r = request.app.state.backend.drop_vectors(who, modelId) or {}
    except BackendError as e:
        return _models(request, who, e.detail, _status(e))
    more = " More remain: drop again to go on." if r.get("more") else ""
    return _models(request, who, f"Dropped {r.get('dropped', 0)} vectors of {modelId}.{more}")


# ------------------------------------------------------------------------------------------------------------------ embedding policies
def _policies(request: Request, who, under: str, notice: str | None = None, status_code: int = 200, form: dict | None = None):
    policy = None
    if under:
        try:
            policy = request.app.state.backend.embed_policy(who, under)
        except BackendError as e:
            if e.status == 404:
                return not_found(request, who)               # a hidden node and a missing one look the same
            if e.status != 400:
                return _refused(request, who, e, "Embedding policies")
            notice, status_code = e.detail, 400
    q = request.query_params
    return page(request, "admin_embed_policies.html", who, status_code=status_code, under=under, policy=policy, residencies=RESIDENCIES,
                csrf=request.app.state.auth.csrf(who), notice=notice or DONE.get(q.get("done", "")), change=q.get("change"), form=form or {})


@router.get(POLICIES, response_class=HTMLResponse)
def policies(request: Request, under: str = ""):
    under = under.strip()
    who, go = _gate(request, POLICIES + ("?" + urlencode({"under": under}) if under else ""))
    return go or _policies(request, who, under)


@router.post(POLICIES)
def set_policy(request: Request, node: str = Form(""), maxResidency: str = Form(""), locked: str = Form(""), reason: str = Form(""),
               csrf: str = Form("")):
    who, go = _gate(request, POLICIES)
    if go:
        return go
    node = node.strip()
    form = {"maxResidency": maxResidency, "locked": bool(locked), "reason": reason}
    if not request.app.state.auth.csrf_ok(who, csrf):
        return _policies(request, who, node, EXPIRED, 403, form)
    try:
        answer = request.app.state.backend.set_embed_policy(who, node, maxResidency, bool(locked), reason.strip() or None) or {}
    except BackendError as e:
        if e.status == 404:
            return not_found(request, who)
        return _policies(request, who, node, e.detail, _status(e), form)
    return _done(POLICIES, "proposed" if answer.get("state") == "PROPOSED" else "applied", answer, under=node)


# -------------------------------------------------------------------------------------------------------------------------- the status
@router.get("/status", response_class=HTMLResponse)
def status(request: Request):
    """Everyone signed in sees the embedder's path and residency; those who manage models also see what the server tells them."""
    who, go = _gate(request, "/status")
    if go:
        return go
    backend = request.app.state.backend
    public, admin, note, error = None, None, None, None
    try:
        e = backend.readiness(who).get("embedder")
        if e is not None:
            hosted = e.get("hosted") or {}
            # without a hosted endpoint the embedder is in this server or its worker, so texts stay local
            public = {"path": hosted.get("path") or e.get("mode"),
                      "residency": hosted.get("residency") or (None if e.get("mode") == "off" else "local")}
    except BackendError as x:
        error = x.detail
    if set(who.powers or ()) & {"*", "llm.manage"}:
        try:
            got = backend.search_status(who)
            admin = got.get("embedder", got)
        except BackendError as x:
            if x.status == 404:
                note = "This server does not report the details for administrators."
            elif x.status != 403:
                note = x.detail
    return page(request, "status.html", who, public=public, admin=admin, note=note, error=error)
