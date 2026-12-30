# Copyright (c) 2026 Ashutosh Sinha. All rights reserved. Sūci UI. Proprietary: see LICENSE.
"""Graph > Query. Thin, as every console page: Sūci Server compiles and runs the SPARQL, scopes it to what the person may read and says
why it refused; the console posts the form (with a session-bound token) and draws the W3C SPARQL JSON results it gets back. Every value is
escaped; IRIs link to the node page. The server's one-sentence errors are shown as they are, and no timing is ever shown.

Pages: the query form with results (`/graph`), one node with its edges (`/graph/node`), the knowledge graphs in scope (`/graph/kgs`) and the WebGL
explorer (`/graph/explore`; its two JSON feeds pass the server's neighbourhood and expand answers on as they are: the browser only draws them).
"""
from __future__ import annotations

from urllib.parse import urlencode

from fastapi import APIRouter, Form, Request
from fastapi.responses import HTMLResponse, JSONResponse

from app.core.backend import BackendError
from app.routes import asof
from app.routes.admin_routes import _gate, _refused, crumbs
from app.routes.common import ident, page

router = APIRouter(prefix="/graph")

MAX_QUERY = 32 * 1024                   # the server's limit for the query text
EXAMPLES = [
    {"name": "Ten things and their labels", "text": "SELECT ?s ?label WHERE { ?s <http://www.w3.org/2000/01/rdf-schema#label> ?label } LIMIT 10"},
    {"name": "Things and their types", "text": "SELECT ?s ?type WHERE { ?s a ?type } LIMIT 20"},
    {"name": "Is there any Mention?", "text": "ASK { ?m a <urn:suci:vocab:Mention> }"},
    {"name": "Mentions and their labels", "text": "SELECT ?m ?label WHERE { ?m a <urn:suci:vocab:Mention> . ?m <urn:suci:vocab:label> ?label } LIMIT 20"},
    {"name": "What links to a node", "text": "SELECT ?from ?p WHERE { ?from ?p <urn:suci:example> } LIMIT 20"},
]


def _status(e: BackendError) -> int:
    return e.status if 400 <= e.status < 600 else 502


def _words(e: BackendError) -> str:
    """The server's sentence as it is; the failure sentence carries a queryId to quote to an administrator."""
    qid = (e.body or {}).get("queryId")
    return f"{e.detail} (query {qid})" if qid and str(qid) not in e.detail else e.detail


def _form(request: Request, who, under: str | None, status_code: int = 200, **kw):
    try:
        browse = request.app.state.backend.stacks(who, under, request.query_params.get("after"))
    except BackendError as e:
        return _refused(request, who, e, "Graph")
    form = {"query": "", "under": under or "", "graphs": "editions", "limit": "1000", "validAt": "", "knownAt": "", "shelf": "", **kw.pop("form", {})}
    when = asof.pair(form["validAt"], form["knownAt"])
    scope = when.query + ("&" + urlencode({"shelf": form["shelf"]}) if form["shelf"] else "")
    return page(request, "graph.html", who, status_code=status_code, asof=when, scope_q=scope, form=form, examples=EXAMPLES, children=browse.get("children", []),
                more=browse.get("next"), crumbs=crumbs(under), csrf=request.app.state.auth.csrf(who), max_query=MAX_QUERY, **kw)


@router.get("", response_class=HTMLResponse)
def graph(request: Request, under: str | None = None, q: str | None = None, shelf: str = "", validAt: str = "", knownAt: str = ""):
    when = asof.pair(validAt, knownAt)
    back = urlencode({k: v for k, v in (("under", under), ("shelf", shelf)) if v} | when.params)
    who, go = _gate(request, "/graph" + ("?" + back if back else ""))
    return go or _form(request, who, under or None, form={"query": q or "", "shelf": shelf, "validAt": when.valid_at, "knownAt": when.known_at})


@router.post("", response_class=HTMLResponse)
def run(request: Request, query: str = Form(""), under: str = Form(""), graphs: str = Form("editions"), limit: str = Form("1000"),
        validAt: str = Form(""), knownAt: str = Form(""), shelf: str = Form(""), csrf: str = Form("")):
    who, go = _gate(request, "/graph")
    if go:
        return go
    form = {"query": query, "under": under.strip(), "graphs": graphs, "limit": limit, "validAt": asof.utc(validAt), "knownAt": asof.utc(knownAt), "shelf": shelf.strip()}
    if not request.app.state.auth.csrf_ok(who, csrf):
        return _form(request, who, form["under"] or None, 403, form=form, notice="This form has expired. Please try again.")
    if not query.strip():
        return _form(request, who, form["under"] or None, 400, form=form, error="Write a query first.")
    if len(query.encode()) > MAX_QUERY:
        return _form(request, who, form["under"] or None, 413, form=form, error=f"This query is over {MAX_QUERY // 1024} KiB, the most the server takes.")
    try:
        lim = int(limit or 1000)
    except ValueError:
        return _form(request, who, form["under"] or None, 400, form=form, error="The limit must be a whole number.")
    body = {"query": query, "graphs": graphs, "limit": lim,
            **{k: v for k, v in (("under", form["under"]), ("validAt", form["validAt"]), ("knownAt", form["knownAt"]), ("shelf", form["shelf"])) if v}}
    try:
        res = request.app.state.backend.graph_query(who, body)
    except BackendError as e:
        return _form(request, who, form["under"] or None, _status(e), form=form, error=_words(e))
    res = res or {}
    return _form(request, who, form["under"] or None, form=form, result=res, vars=(res.get("head") or {}).get("vars", []),
                 rows=(res.get("results") or {}).get("bindings", []), ask=res.get("boolean"))


@router.get("/node", response_class=HTMLResponse)
def node(request: Request, iri: str = "", cursor: str | None = None, shelf: str = "", validAt: str = "", knownAt: str = ""):
    when = asof.pair(validAt, knownAt)
    extra = ({"shelf": shelf} if shelf else {}) | when.params
    path = "/graph/node?" + urlencode({"iri": iri} | extra)
    who, go = _gate(request, path)
    if go:
        return go
    try:
        n = request.app.state.backend.graph_node(who, iri, cursor, extra=extra)
    except BackendError as e:
        return _refused(request, who, e, "Node")
    return page(request, "graph_node.html", who, asof=when, shelf=shelf, scope_q="&" + urlencode(extra) if extra else "", iri=iri, n=n.get("node") or {}, edges=n.get("edges", []), more=n.get("next"),
                truncated=n.get("truncated"), first=not cursor)


@router.get("/kgs", response_class=HTMLResponse)
def kgs(request: Request):
    who, go = _gate(request, "/graph/kgs")
    if go:
        return go
    try:
        data = request.app.state.backend.graph_kgs(who)
    except BackendError as e:
        return _refused(request, who, e, "Knowledge graphs")
    return page(request, "graph_kgs.html", who, kgs=(data or {}).get("kgs", []), truncated=bool((data or {}).get("truncated")))


# ------------------------------------------------------------------------------------------------------------------------- explorer
EXPLORE_HOPS = ("1", "2", "3")


def _feed(request: Request, call, allowed: tuple[str, ...]):
    """The explorer's JSON feed: only the named query parameters go to the server, its answer comes back unchanged, and a refusal is its one
    sentence in {detail}. Signed out is a plain 401 (a script cannot follow the sign-in page)."""
    who = ident(request)
    headers = {"Cache-Control": "no-store"}
    if not who:
        return JSONResponse({"detail": "Sign in to explore the graph."}, status_code=401, headers=headers)
    params = {k: v for k, v in request.query_params.items() if k in allowed and v}
    try:
        return JSONResponse(call(who, params), headers=headers)
    except BackendError as e:
        return JSONResponse({"detail": _words(e), "code": e.code}, status_code=_status(e), headers=headers)


@router.get("/explore", response_class=HTMLResponse)
def explore(request: Request, iri: str = "", hops: str = "1", limit: str = "500", shelf: str = "", validAt: str = "", knownAt: str = ""):
    when = asof.pair(validAt, knownAt)
    scope = ({"shelf": shelf} if shelf else {}) | when.params
    path = "/graph/explore" + ("?" + urlencode(({"iri": iri, "hops": hops, "limit": limit} if iri else {}) | scope) if iri or scope else "")
    who, go = _gate(request, path)
    if go:
        return go
    return page(request, "explorer.html", who, asof=when, shelf=shelf, scope_q="&" + urlencode(scope) if scope else "", form={"iri": iri.strip(), "hops": hops if hops in EXPLORE_HOPS else "1", "limit": limit})


@router.get("/explore/data")
def explore_data(request: Request):
    return _feed(request, request.app.state.backend.graph_neighbourhood, ("iri", "hops", "limit", "under", "shelf", "validAt", "knownAt"))


@router.get("/explore/expand")
def explore_expand(request: Request):
    return _feed(request, request.app.state.backend.graph_expand, ("iri", "group", "cursor", "limit", "under", "shelf", "validAt", "knownAt"))
