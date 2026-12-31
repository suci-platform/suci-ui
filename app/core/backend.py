# Copyright (c) 2026 Ashutosh Sinha. All rights reserved. Sūci UI. Proprietary: see LICENSE.
"""The client for Sūci Server's REST API (as drishti-console's core/backend.py): every call goes through the cluster-aware client, so any
server answers and a failed one is skipped. The console holds no business logic: it asks, the server decides.
"""
from __future__ import annotations

from urllib.parse import quote

import httpx

from app.core.cluster import ClusterClient, NoServerAvailable

API = "/api/v1"


class BackendError(RuntimeError):
    """A refusal or failure from the server: its HTTP status, its SUC-nnnn code and its words."""

    def __init__(self, status: int, code: str | None, detail: str, body: dict | None = None):
        super().__init__(f"{status} {code or ''} {detail}".strip())
        self.status, self.code, self.detail, self.body = status, code, detail, body or {}


class BackendClient:
    def __init__(self, cluster: ClusterClient):
        self.cluster = cluster
        self.last_node: str | None = None

    # ------------------------------------------------------------------------------------------------------------------------- calls
    def _send(self, method: str, path: str, ident, headers_extra: dict | None = None, **kw):
        r = self._response(method, path, ident, headers_extra, **kw)
        return r.json() if r.content else None

    def _response(self, method: str, path: str, ident, headers_extra: dict | None = None, **kw):
        try:
            r = self.cluster.request(method, API + path, headers={**ident.headers(), **(headers_extra or {})}, **kw)
        except NoServerAvailable as e:
            raise BackendError(503, "SUC-5003", "no Sūci server is reachable") from e
        self.last_node = r.headers.get("Suci-Node") or self.last_node
        if r.status_code >= 400:
            try:
                body = r.json()
            except ValueError:
                body = {}
            raise BackendError(r.status_code, body.get("code"), body.get("detail") or r.reason_phrase, body if isinstance(body, dict) else None)
        return r

    def _get(self, path: str, ident, **kw):
        return self._send("GET", path, ident, **kw)

    # ------------------------------------------------------------------------------------------------------------------------- auth
    def login(self, username: str, password: str, service) -> dict:
        return self._send("POST", "/auth/login", service, json={"username": username, "password": password})

    def demo_people(self, service) -> list | None:
        """S18: the demo people and their roles for the sign-in page, or None when the server is not under the demo mark (it answers 404)."""
        try:
            return self._get("/auth/demo-people", service) or []
        except BackendError as e:
            if e.status == 404:
                return None
            raise

    def auth_methods(self, service) -> dict:
        """How people may sign in here: {password: true, oidc: {label} | None}."""
        return self._get("/auth/methods", service) or {}

    def oidc_start(self, return_to: str, service) -> dict:
        """Where to send the person to sign in with the provider: {authorizeUrl, state}. The server keeps the nonce and PKCE verifier."""
        return self._send("POST", "/auth/oidc/start", service, json={"returnTo": return_to})

    def oidc_finish(self, state: str, code: str, service) -> dict:
        """The server exchanges the code and checks the ID token: {user, returnTo}."""
        return self._send("POST", "/auth/oidc/finish", service, json={"state": state, "code": code})

    def open_session(self, username: str, seconds: int, service) -> dict:
        """Opens a sign-in session on the server for a user it has just verified: {id, expiresAt, user, admin}."""
        return self._send("POST", "/auth/sessions", service, json={"username": username, "seconds": seconds})

    def session(self, session_id: str, service) -> dict:
        """Whether a session still stands, with its user as they are now; 401 when it ended."""
        return self._get(f"/auth/sessions/{quote(session_id, safe='')}", service)

    def end_session(self, session_id: str, service) -> None:
        self._send("DELETE", f"/auth/sessions/{quote(session_id, safe='')}", service)

    def console_settings(self, service) -> dict:
        """The console.* Admin override rows the server keeps (read at the console's start)."""
        return self._get("/console/settings", service) or {}

    # ------------------------------------------------------------------------------------------------------------------------ shell
    def me(self, ident) -> dict:
        return self._get("/me", ident)

    def shell(self, ident) -> dict:
        """The shell model for this person: menus and tiles already decided by the server."""
        return self._get("/shell", ident)

    # ------------------------------------------------------------------------------------------------------------------------ admin
    def admin_directory(self, ident, under: str | None = None) -> list:
        """The management view: what nodes hold, never what documents say."""
        return self._get("/admin/directory", ident, params={"under": under} if under else None) or []

    def admin_roles(self, ident, at: str | None = None) -> dict:
        """Who holds which role at a node and why, the catalogue, the requests waiting, and what this person may do."""
        return self._get("/admin/roles", ident, params={"at": at} if at else None)

    def grant_role(self, ident, principal: str, role: str, scope: str | None, reason: str) -> dict:
        return self._send("POST", "/admin/roles/assignments", ident, json={"principal": principal, "role": role, "scope": scope or None, "reason": reason})

    def approve_role(self, ident, change_id: str) -> dict:
        return self._send("POST", f"/admin/roles/changes/{quote(change_id, safe='')}/approve", ident)

    def end_role(self, ident, assignment_id: str) -> dict:
        return self._send("POST", f"/admin/roles/assignments/{quote(assignment_id, safe='')}/end", ident)

    def admin_audit(self, ident, days: int = 7, privileged: bool = False) -> dict:
        return self._get("/admin/audit", ident, params={"days": days, "privileged": str(privileged).lower()})

    # ----------------------------------------------------------------------------------------------------------------------- stacks
    def stacks(self, ident, under: str | None = None, after: str | None = None) -> dict:
        """What sits under a node (the Libraries, without one) that this person can see, with what they may do at each."""
        params = {k: v for k, v in (("under", under), ("after", after)) if v}
        return self._get("/stacks", ident, params=params or None)

    def create_node(self, ident, parent: str, rdn: str, type_: str, name: str | None) -> dict:
        return self._send("POST", "/stacks", ident, json={"parent": parent, "rdn": rdn, "type": type_, "name": name or None})

    def rename_node(self, ident, node: str, name: str) -> dict:
        return self._send("PATCH", "/stacks", ident, json={"node": node, "name": name})

    def upload(self, ident, volume: str, file_name: str, content: bytes, content_type: str | None, classification: str | None = None,
               effective_at: str | None = None, expires_at: str | None = None) -> dict:
        """A new Edition of a Volume, through the Receiving Dock: {acquisitionId, cardId, edition, ...}."""
        params = {k: v for k, v in (("volume", volume), ("fileName", file_name), ("classification", classification), ("effectiveAt", effective_at),
                                    ("expiresAt", expires_at)) if v}
        return self._send("POST", "/acquisitions", ident, params=params, content=content,
                          headers_extra={"Content-Type": content_type or "application/octet-stream"})

    def editions(self, ident, volume: str, as_of: dict | None = None) -> list:
        """as_of is the Time Machine's pair, {validAt?, knownAt?}: the server then answers with what this person could have read then."""
        return self._get("/editions", ident, params={"volume": volume, **(as_of or {})}) or []

    def edition_content(self, ident, card_id: str, as_of: dict | None = None):
        """The Edition door: the server checks the reader again and answers the bytes (the httpx response, for its headers)."""
        return self._response("GET", f"/editions/{quote(card_id, safe='')}/content", ident, params=as_of or None, timeout=30.0)

    def ticks(self, ident, volume: str) -> dict:
        """{volume, marks:[{at, version}], truncated}: for one Volume only."""
        return self._get(f"/stacks/{quote(volume, safe='')}/ticks", ident)

    # -------------------------------------------------------------------------------------------------- reading rooms and the Librarian
    def reading_rooms(self, ident, cursor: str | None = None) -> dict:
        return self._get("/reading-rooms", ident, params={"cursor": cursor} if cursor else None)

    def librarian_there(self, ident, shelf_id: str) -> bool:
        """False when the server has no Librarian (404 or 501 on the ask address): the panel is then not drawn. Asked with GET, which
        asks no question: a server that has the address answers that the method is not allowed."""
        try:
            self._response("GET", f"/reading-rooms/{quote(shelf_id, safe='')}/ask", ident)
        except BackendError as e:
            return e.status not in (404, 501)
        return True

    def ask(self, ident, shelf_id: str, body: dict) -> dict:
        """One question (the whole answer at once). The server's askKey makes a retry free. An answer may take its 30 s."""
        return self._send("POST", f"/reading-rooms/{quote(shelf_id, safe='')}/ask", ident, json=body,
                          headers_extra={"Accept": "application/json"}, timeout=40.0)

    # -------------------------------------------------------------------------------------------------------------------- ontologies
    def ontologies(self, ident) -> dict:
        """Ontologies with their Editions, newest first, and what this person may do: {ontologies, you:{publish}}."""
        return self._get("/ontologies", ident)

    def publish_ontology(self, ident, bundle: bytes) -> dict:
        """Publishes a bundle.json as an ontology Edition (201, or 200 when the same bytes were published before)."""
        return self._send("POST", "/ontologies", ident, content=bundle, headers_extra={"Content-Type": "application/json"})

    def ontology_edition(self, ident, version_iri: str) -> dict:
        return self._get("/ontologies/edition", ident, params={"versionIri": version_iri})

    def node_ontologies(self, ident, at: str) -> dict:
        """A node's direct, inherited and effective bindings, and whether this person may bind here."""
        return self._get("/stacks/ontologies", ident, params={"at": at})

    def preview_binding(self, ident, at: str, ontology_iri: str, version_iri: str | None, action: str) -> dict:
        body = {"at": at, "ontologyIri": ontology_iri, "action": action, **({"versionIri": version_iri} if version_iri else {})}
        return self._send("POST", "/stacks/ontologies/preview", ident, json=body)

    def bind_ontology(self, ident, at: str, ontology_iri: str, version_iri: str) -> dict:
        return self._send("PUT", "/stacks/ontologies", ident, json={"at": at, "ontologyIri": ontology_iri, "versionIri": version_iri})

    def unbind_ontology(self, ident, at: str, ontology_iri: str) -> None:
        self._send("DELETE", "/stacks/ontologies", ident, params={"at": at, "ontologyIri": ontology_iri})

    # ------------------------------------------------------------------------------------------------------------------------ hold shelf
    def holds(self, ident, under: str | None = None) -> dict:
        """The open holds under a node that this person may review: {holds:[...]}, each with its own `you` flags."""
        return self._get("/holdshelf", ident, params={"under": under} if under else None)

    def hold(self, ident, hold_id: str) -> dict:
        """One hold: its SHACL report (Turtle), the report's SHA-256 and the bindings used, with `you:{revalidate, release}`."""
        return self._get(f"/holdshelf/{quote(hold_id, safe='')}", ident)

    def hold_act(self, ident, hold_id: str, action: str, reason: str | None = None) -> dict:
        """action is revalidate, release or withdraw; release and withdraw carry a reason."""
        return self._send("POST", f"/holdshelf/{quote(hold_id, safe='')}/{action}", ident, **({"json": {"reason": reason}} if reason is not None else {}))

    # ------------------------------------------------------------------------------------------------------------------------- graph
    def graph_query(self, ident, body: dict) -> dict:
        """W3C SPARQL JSON results plus truncated, truncatedBy, validAt, knownAt, queryId. Errors are the server's one sentence."""
        return self._send("POST", "/graph/query", ident, json=body)

    def graph_node(self, ident, iri: str, cursor: str | None = None, direction: str = "both", extra: dict | None = None) -> dict:
        """extra: shelf, validAt, knownAt."""
        params = {k: v for k, v in (("iri", iri), ("dir", direction), ("cursor", cursor)) if v} | (extra or {})
        return self._get("/graph/node", ident, params=params)

    def graph_kgs(self, ident) -> dict:
        return self._get("/graph/kgs", ident)

    def graph_neighbourhood(self, ident, params: dict) -> dict:
        """The explorer's picture: {root, nodes, edges, groups, truncated, next}. Every count in it is already in the person's scope."""
        return self._get("/graph/neighbourhood", ident, params=params)

    def graph_expand(self, ident, params: dict) -> dict:
        """One group of a node's leaves, a page at a time: {nodes, edges, count, truncated, next}."""
        return self._get("/graph/expand", ident, params=params)

    # ------------------------------------------------------------------------------------------------------------------------- search
    def search(self, ident, body: dict) -> dict:
        """{hits:[{edition, cardId, volume, volumeName, version, title, chunk:{heading, snippet, highlights}, ranks?}], truncated, validAt, knownAt}."""
        return self._send("POST", "/search", ident, json=body)

    def search_indexing(self, ident, node: str) -> dict:
        return self._get("/search/indexing", ident, params={"node": node})

    def set_search_indexing(self, ident, node: str, indexed: bool, reason: str) -> dict:
        """Off applies at once (and deletes the passages there); on is only proposed, for a second person to approve."""
        return self._send("PUT", "/search/indexing", ident, json={"node": node, "indexed": indexed, "reason": reason})

    # ------------------------------------------------------------------------------------------------------------------- access explorer
    def access(self, ident, question: str, params: dict) -> dict:
        """question is why, who or what; the params are the server's own names."""
        return self._get(f"/access/{question}", ident, params=params)

    # ------------------------------------------------------------------------------------------------ embedding models and policies (S15)
    def search_models(self, ident) -> list:
        return (self._get("/search/models", ident, params={"coverage": "true"}) or {}).get("models", [])

    def propose_model(self, ident, body: dict) -> dict:
        return self._send("POST", "/search/models", ident, json=body)

    def use_model(self, ident, model_id: str, reason: str | None) -> dict:
        return self._send("POST", f"/search/models/{quote(model_id, safe='')}/use", ident, json={"reason": reason} if reason else {})

    def drop_vectors(self, ident, model_id: str) -> dict:
        """The server deletes for up to 20 seconds at a time, so the call waits longer than others; `more` says to ask again."""
        return self._send("POST", f"/search/models/{quote(model_id, safe='')}/drop-vectors", ident, json={}, timeout=30.0)

    def embed_policy(self, ident, under: str) -> dict:
        return self._get("/embed-policies", ident, params={"under": under})

    def set_embed_policy(self, ident, node: str, residency: str, locked: bool, reason: str | None) -> dict:
        """Widening is only proposed ({state: PROPOSED}); narrowing applies at once ({state: APPLIED})."""
        body = {"node": node, "maxResidency": residency, "locked": locked, **({"reason": reason} if reason else {})}
        return self._send("PUT", "/embed-policies", ident, json=body)

    def readiness(self, ident) -> dict:
        """The answering server's readiness. A node that is not ready answers 503 with the same body."""
        try:
            return self._get("/health/ready", ident) or {}
        except BackendError as e:
            if "embedder" in e.body or "status" in e.body:
                return e.body
            raise

    def search_status(self, ident) -> dict:
        """The embedder as administrators see it."""
        return self._get("/search/status", ident) or {}

    # --------------------------------------------------------------------------------------------------------------------- approvals
    def changes(self, ident, state: str | None = None, mine: bool = False) -> dict:
        params = {**({"state": state} if state else {}), **({"mine": "true"} if mine else {})}
        return self._get("/admin/changes", ident, params=params or None)

    def change(self, ident, change_id: str) -> dict:
        return self._get(f"/admin/changes/{quote(change_id, safe='')}", ident)

    def change_act(self, ident, change_id: str, action: str, body: dict | None = None) -> dict:
        """action is approve (note?), reject (reason) or withdraw."""
        return self._send("POST", f"/admin/changes/{quote(change_id, safe='')}/{action}", ident, json=body or {})

    # ------------------------------------------------------------------------------------------------------------------- change feed
    def feed_pull(self, ident, cursor: str | None = None, under: str | None = None, kinds: str | None = None) -> dict:
        """{events, cursor}. Without a cursor the server starts a feed; with one, the page after it."""
        params = {k: v for k, v in (("cursor", cursor), ("under", under), ("kinds", kinds)) if v}
        return self._get("/feed", ident, params=params or None)

    def feed_close(self, ident, cursor: str) -> None:
        self._send("DELETE", "/feed", ident, params={"cursor": cursor})

    # ------------------------------------------------------------------------------------------------------ model cards and exams
    def model_cards(self, ident, model: str | None = None) -> list:
        return (self._get("/models/cards", ident, params={"model": model} if model else None) or {}).get("cards", [])

    def model_card(self, ident, card_id: str) -> dict:
        """One card with the examRuns that tested exactly it."""
        return self._get(f"/models/cards/{quote(card_id, safe='')}", ident)

    def model_card_versions(self, ident, card_id: str) -> list:
        return (self._get(f"/models/cards/{quote(card_id, safe='')}/versions", ident) or {}).get("cards", [])

    def exam_runs(self, ident) -> list:
        return (self._get("/exams/runs", ident) or {}).get("runs", [])

    def exam_run(self, ident, run_id: str) -> dict:
        return self._get(f"/exams/runs/{quote(run_id, safe='')}", ident)

    def exam_report(self, ident, run_id: str) -> dict:
        return self._get(f"/exams/runs/{quote(run_id, safe='')}/report", ident)

    # ----------------------------------------------------------------------------------------------------------------------- shelves
    def shelves(self, ident, kind: str | None = None, under: str | None = None, cursor: str | None = None) -> dict:
        """{shelves, cursor}: a page of the Shelves this person sees, never a total."""
        params = {k: v for k, v in (("kind", kind), ("under", under), ("cursor", cursor)) if v}
        return self._get("/shelves", ident, params=params or None)

    def shelf(self, ident, shelf_id: str) -> dict:
        """One Shelf; `rule` and `nodes` are there for editors only, `etag` for changes."""
        return self._get(f"/shelves/{quote(shelf_id, safe='')}", ident)

    def shelf_create(self, ident, body: dict) -> dict:
        return self._send("POST", "/shelves", ident, json=body)

    def shelf_patch(self, ident, shelf_id: str, body: dict, etag: str) -> dict:
        return self._send("PATCH", f"/shelves/{quote(shelf_id, safe='')}", ident, json=body, headers_extra={"If-Match": etag})

    def shelf_retire(self, ident, shelf_id: str) -> None:
        self._send("DELETE", f"/shelves/{quote(shelf_id, safe='')}", ident)

    def shelf_members(self, ident, shelf_id: str, cursor: str | None = None, valid_at: str | None = None, known_at: str | None = None) -> dict:
        """{members, cursor}."""
        params = {k: v for k, v in (("cursor", cursor), ("validAt", valid_at), ("knownAt", known_at)) if v}
        return self._get(f"/shelves/{quote(shelf_id, safe='')}/members", ident, params=params or None)

    def shelf_add_member(self, ident, shelf_id: str, node: str, effect: str = "INCLUDE", pinned: int | None = None) -> None:
        self._send("POST", f"/shelves/{quote(shelf_id, safe='')}/members", ident,
                   json={"members": [{"node": node, "effect": effect, "pinnedEditionNo": pinned}]})

    def shelf_remove_member(self, ident, shelf_id: str, node: str, effect: str | None = None) -> None:
        self._send("DELETE", f"/shelves/{quote(shelf_id, safe='')}/members", ident,
                   params={"node": node, **({"effect": effect} if effect else {})})

    def shelf_share(self, ident, shelf_id: str, principal: str, role: str, reason: str) -> dict:
        """{state: SHARED}, or {changeId, state: PROPOSED, reason} when a second person must approve."""
        return self._send("POST", f"/shelves/{quote(shelf_id, safe='')}/shares", ident, json={"principal": principal, "role": role, "reason": reason})

    def shelf_revoke(self, ident, shelf_id: str, principal: str) -> None:
        self._send("DELETE", f"/shelves/{quote(shelf_id, safe='')}/shares/{quote(principal, safe='')}", ident)

    def shelf_propose(self, ident, shelf_id: str, action: str, home: str, reason: str) -> dict:
        return self._send("POST", f"/shelves/{quote(shelf_id, safe='')}/proposals", ident, json={"action": action, "home": home, "reason": reason})

    def rule_validate(self, ident, rule: str) -> dict:
        return self._send("POST", "/shelves/rules/validate", ident, json={"rule": rule})

    def rule_preview(self, ident, rule: str) -> dict:
        """{members}: the first page only, under the author's own scope."""
        return self._send("POST", "/shelves/rules/preview", ident, json={"rule": rule})

    # ------------------------------------------------------------------------------------------------------------------------- dock
    def acquisitions(self, ident, volume: str | None = None, limit: int = 50) -> list:
        """Mine, newest first; or a Volume's (for those who write there)."""
        params = {"limit": limit, **({"volume": volume} if volume else {})}
        return self._get("/acquisitions", ident, params=params) or []

    def acquisition(self, ident, acquisition_id: str) -> dict:
        return self._get(f"/acquisitions/{quote(acquisition_id, safe='')}", ident)

    # ----------------------------------------------------------------------------------------------------------------------- people
    def people(self, ident, q: str | None = None, kind: str | None = None) -> list:
        params = {k: v for k, v in (("q", q), ("kind", kind)) if v}
        return self._get("/admin/people", ident, params=params or None) or []

    def person(self, ident, principal: str) -> dict:
        return self._get(f"/admin/people/{quote(principal, safe='')}", ident)

    def add_person(self, ident, principal: str, kind: str, name: str, library: str | None) -> dict:
        return self._send("POST", "/admin/people", ident, json={"id": principal, "kind": kind, "name": name, "library": library or None})

    def set_active(self, ident, principal: str, active: bool) -> dict:
        return self._send("POST", f"/admin/people/{quote(principal, safe='')}/{'activate' if active else 'deactivate'}", ident)

    def add_member(self, ident, group: str, member: str) -> dict:
        return self._send("POST", f"/admin/people/{quote(group, safe='')}/members", ident, json={"member": member})

    def remove_member(self, ident, group: str, member: str) -> dict:
        return self._send("DELETE", f"/admin/people/{quote(group, safe='')}/members/{quote(member, safe='')}", ident)

    def issue_key(self, ident, principal: str, label: str | None, days: int | None) -> dict:
        """A new access key: the answer carries the secret, once."""
        return self._send("POST", f"/admin/people/{quote(principal, safe='')}/keys", ident, json={"label": label or None, "days": days})

    def revoke_key(self, ident, principal: str, key_id: str) -> dict:
        return self._send("POST", f"/admin/people/{quote(principal, safe='')}/keys/{quote(key_id, safe='')}/revoke", ident)

    # ------------------------------------------------------------------------------------------------------------------ diff and ripple
    def edition_diff(self, ident, volume: str, frm: str, to: str, cursor: str | None = None) -> dict:
        """The diff, or {state: PENDING, jobId, sentence} (202) while it is being worked out."""
        params = {k: v for k, v in (("volume", volume), ("from", frm), ("to", to), ("cursor", cursor)) if v}
        return self._get("/editions/diff", ident, params=params)

    def tasks(self, ident, state: str) -> list:
        return self._get("/tasks", ident, params={"state": state}).get("items", [])

    def task(self, ident, task_id: str) -> dict:
        return self._get(f"/tasks/{quote(task_id, safe='')}", ident)

    def close_task(self, ident, task_id: str, state: str, note: str) -> dict:
        return self._send("POST", f"/tasks/{quote(task_id, safe='')}/close", ident, json={"state": state, "note": note})

    def affected(self, ident, card_id: str) -> list:
        return self._get(f"/editions/{quote(card_id, safe='')}/affected", ident).get("items", [])

    def notices(self, ident) -> list:
        return self._get("/notices", ident).get("items", [])

    def notice_seen(self, ident, answer_id: str) -> None:
        self._send("POST", f"/notices/{quote(answer_id, safe='')}/seen", ident)

    def ripple_run(self, ident, card_id: str) -> dict:
        return self._get(f"/ripples/{quote(card_id, safe='')}", ident)

    def volume_owner(self, ident, volume_id: str) -> dict:
        return self._get(f"/volumes/{quote(volume_id, safe='')}/owner", ident)

    def set_volume_owner(self, ident, volume_id: str, body: dict) -> dict:
        return self._send("PUT", f"/volumes/{quote(volume_id, safe='')}/owner", ident, json=body)

    # -------------------------------------------------------------------------- governance: walls, break-glass, records, privacy (S17)
    def gov(self, ident, method: str, parts: tuple, body: dict | None = None, params: dict | None = None):
        """One call to a governance door. `parts` are the path's segments, each quoted, so an id can never name another address."""
        kw = {**({"json": body} if body is not None else {}), **({"params": params} if params else {})}
        return self._send(method, "/" + "/".join(quote(str(p), safe="") for p in parts), ident, **kw)

    def cluster_status(self) -> dict:
        """For Admin > Cluster: the map as this console sees it, and each server's readiness now (asked directly, not balanced)."""
        try:
            self.cluster.refresh()
            fresh = True
        except NoServerAvailable:
            fresh = False
        rows = []
        for m in self.cluster.members:
            rows.append({**m, **self.cluster.probe(m)})
        return {"epoch": self.cluster.epoch, "fresh": fresh, "members": rows, "lastServer": self.last_node}

    def cluster_view(self) -> dict:
        """For the top bar: which server answered last and how many are live."""
        return {"server": self.last_node or (self.cluster.members[0]["node_id"] if self.cluster.members else "?"),
                "members": len(self.cluster.members)}


def make_client(servers: list[str], zone: str | None = None, transport: httpx.BaseTransport | None = None) -> BackendClient:
    return BackendClient(ClusterClient(seeds=servers, zone=zone, transport=transport))
