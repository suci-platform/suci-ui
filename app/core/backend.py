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

    def cluster_view(self) -> dict:
        """For the top bar: which server answered last and how many are live."""
        return {"server": self.last_node or (self.cluster.members[0]["node_id"] if self.cluster.members else "?"),
                "members": len(self.cluster.members)}


def make_client(servers: list[str], zone: str | None = None, transport: httpx.BaseTransport | None = None) -> BackendClient:
    return BackendClient(ClusterClient(seeds=servers, zone=zone, transport=transport))
