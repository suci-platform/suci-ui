# Copyright (c) 2026 Ashutosh Sinha. All rights reserved. Sūci UI. Proprietary: see LICENSE.
"""Graph > Ontologies. Thin, as every console page: Sūci Server holds the ontology Editions and the bindings to nodes, decides who may
publish and bind, and says what a change would do before it is made; the console draws those answers and posts forms (each with a
session-bound token) back. Buttons appear only where the server said the person may act.

Pages: the list of ontologies and their Editions (with Publish), one Edition (its Turtle and signature), and the bindings on a node
(direct, inherited, effective) with Bind and Unbind, each going through the server's impact preview and a confirm step.
"""
from __future__ import annotations

from urllib.parse import urlencode

from fastapi import APIRouter, File, Form, Request, UploadFile
from fastapi.responses import HTMLResponse, RedirectResponse

from app.core.backend import BackendError
from app.routes.admin_routes import _gate, _refused, crumbs
from app.routes.common import page

router = APIRouter(prefix="/ontologies")

MAX_BUNDLE = 8 * 1024 * 1024            # the server's limit for a bundle; the console stops a larger one before sending it
DONE = {"published": "Published. The Edition is signed and can no longer change.", "same": "This Edition was published already: nothing changed.",
        "bound": "Bound.", "unbound": "Unbound. History keeps it."}


def _status(e: BackendError) -> int:
    return e.status if 400 <= e.status < 600 else 502


def _list(request: Request, who, notice: str | None = None, status_code: int = 200):
    try:
        model = request.app.state.backend.ontologies(who)
    except BackendError as e:
        return _refused(request, who, e, "Ontologies")
    return page(request, "ontologies.html", who, status_code=status_code, ontologies=model.get("ontologies", []),
                can_publish=bool((model.get("you") or {}).get("publish")), csrf=request.app.state.auth.csrf(who),
                notice=notice or DONE.get(request.query_params.get("done", "")), max_mb=MAX_BUNDLE // (1024 * 1024))


@router.get("", response_class=HTMLResponse)
def ontologies(request: Request):
    who, go = _gate(request, "/ontologies")
    return go or _list(request, who)


@router.post("/publish")
async def publish(request: Request, file: UploadFile = File(...), csrf: str = Form("")):
    who, go = _gate(request, "/ontologies")
    if go:
        return go
    if not request.app.state.auth.csrf_ok(who, csrf):
        return _list(request, who, "This form has expired. Please try again.", 403)
    content = await file.read(MAX_BUNDLE + 1)
    if len(content) > MAX_BUNDLE:
        return _list(request, who, f"This bundle is over {MAX_BUNDLE // (1024 * 1024)} MiB, the most the server takes.", 413)
    if not content:
        return _list(request, who, "This file is empty.", 400)
    try:
        edition = request.app.state.backend.publish_ontology(who, content)
    except BackendError as e:
        return _list(request, who, e.detail, _status(e))
    iri = (edition or {}).get("versionIri")
    if not iri:
        return RedirectResponse("/ontologies?done=published", status_code=303)
    return RedirectResponse("/ontologies/edition?" + urlencode({"versionIri": iri}), status_code=303)


@router.get("/edition", response_class=HTMLResponse)
def edition(request: Request, versionIri: str = ""):
    who, go = _gate(request, "/ontologies/edition?" + urlencode({"versionIri": versionIri}))
    if go:
        return go
    try:
        e = request.app.state.backend.ontology_edition(who, versionIri)
    except BackendError as err:
        return _refused(request, who, err, "Ontology Edition")
    return page(request, "ontology_edition.html", who, e=e, sig=e.get("signature") or {})


# ---------------------------------------------------------------------------------------------------------------------------- bindings
def _bindings(request: Request, who, at: str | None, under: str | None, notice: str | None = None, status_code: int = 200):
    backend = request.app.state.backend
    browse = None
    try:
        browse = backend.stacks(who, under, request.query_params.get("after"))
        model = backend.node_ontologies(who, at) if at else None
        options = backend.ontologies(who).get("ontologies", []) if model and (model.get("you") or {}).get("bind") else []
    except BackendError as e:
        return _refused(request, who, e, "Ontology bindings")
    return page(request, "ontology_bindings.html", who, status_code=status_code, at=at, under=under, children=browse.get("children", []),
                more=browse.get("next"), model=model, options=options, crumbs=crumbs(under), csrf=request.app.state.auth.csrf(who),
                notice=notice or DONE.get(request.query_params.get("done", "")))


@router.get("/bindings", response_class=HTMLResponse)
def bindings(request: Request, at: str | None = None, under: str | None = None):
    path = "/ontologies/bindings" + ("?" + urlencode({k: v for k, v in (("at", at), ("under", under)) if v}) if at or under else "")
    who, go = _gate(request, path)
    return go or _bindings(request, who, at or None, under or None)


def _target(at: str) -> str:
    return "/ontologies/bindings?" + urlencode({"at": at})


@router.post("/bindings/preview", response_class=HTMLResponse)
def preview(request: Request, at: str = Form(...), action: str = Form(...), ontologyIri: str = Form(""), versionIri: str = Form(""),
            csrf: str = Form("")):
    who, go = _gate(request, _target(at))
    if go:
        return go
    if not request.app.state.auth.csrf_ok(who, csrf):
        return _bindings(request, who, at, None, "This form has expired. Please try again.", 403)
    if action == "BIND" and versionIri and not ontologyIri:          # the form names only the Edition; the list says which ontology it is of
        try:
            for o in request.app.state.backend.ontologies(who).get("ontologies", []):
                if any(e.get("versionIri") == versionIri for e in o.get("editions", [])):
                    ontologyIri = o["ontologyIri"]
        except BackendError as e:
            return _bindings(request, who, at, None, e.detail, _status(e))
    if action not in ("BIND", "UNBIND") or not ontologyIri or (action == "BIND" and not versionIri):
        return _bindings(request, who, at, None, "Choose an ontology and an Edition first." if action == "BIND" else "Choose what to unbind.", 400)
    try:
        p = request.app.state.backend.preview_binding(who, at, ontologyIri, versionIri or None, action)
    except BackendError as e:
        return _bindings(request, who, at, None, e.detail, _status(e))
    return page(request, "ontology_preview.html", who, p=p, at=at, action=action, ontologyIri=ontologyIri, versionIri=versionIri,
                csrf=request.app.state.auth.csrf(who))


@router.post("/bindings/confirm")
def confirm(request: Request, at: str = Form(...), action: str = Form(...), ontologyIri: str = Form(""), versionIri: str = Form(""),
            csrf: str = Form("")):
    who, go = _gate(request, _target(at))
    if go:
        return go
    if not request.app.state.auth.csrf_ok(who, csrf):
        return _bindings(request, who, at, None, "This form has expired. Please try again.", 403)
    backend = request.app.state.backend
    try:
        if action == "BIND":
            backend.bind_ontology(who, at, ontologyIri, versionIri)
        elif action == "UNBIND":
            backend.unbind_ontology(who, at, ontologyIri)
        else:
            return _bindings(request, who, at, None, "Choose what to do first.", 400)
    except BackendError as e:
        return _bindings(request, who, at, None, e.detail, _status(e))
    return RedirectResponse(_target(at) + "&done=" + ("bound" if action == "BIND" else "unbound"), status_code=303)
