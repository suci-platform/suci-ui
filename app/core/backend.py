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

    def __init__(self, status: int, code: str | None, detail: str):
        super().__init__(f"{status} {code or ''} {detail}".strip())
        self.status, self.code, self.detail = status, code, detail


class BackendClient:
    def __init__(self, cluster: ClusterClient):
        self.cluster = cluster
        self.last_node: str | None = None

    # ------------------------------------------------------------------------------------------------------------------------- calls
    def _send(self, method: str, path: str, ident, **kw):
        try:
            r = self.cluster.request(method, API + path, headers=ident.headers(), **kw)
        except NoServerAvailable as e:
            raise BackendError(503, "SUC-5003", "no Sūci server is reachable") from e
        self.last_node = r.headers.get("Suci-Node") or self.last_node
        if r.status_code >= 400:
            try:
                body = r.json()
            except ValueError:
                body = {}
            raise BackendError(r.status_code, body.get("code"), body.get("detail") or r.reason_phrase)
        return r.json() if r.content else None

    def _get(self, path: str, ident, **kw):
        return self._send("GET", path, ident, **kw)

    # ------------------------------------------------------------------------------------------------------------------------- auth
    def login(self, username: str, password: str, service) -> dict:
        return self._send("POST", "/auth/login", service, json={"username": username, "password": password})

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

    def cluster_view(self) -> dict:
        """For the top bar: which server answered last and how many are live."""
        return {"server": self.last_node or (self.cluster.members[0]["node_id"] if self.cluster.members else "?"),
                "members": len(self.cluster.members)}


def make_client(servers: list[str], zone: str | None = None, transport: httpx.BaseTransport | None = None) -> BackendClient:
    return BackendClient(ClusterClient(seeds=servers, zone=zone, transport=transport))
