# Copyright (c) 2026 Ashutosh Sinha. All rights reserved. Sūci UI. Proprietary: see LICENSE.
"""A stand-in for Sūci Server's REST API (the endpoints the console uses), answering through httpx.MockTransport: it checks the
console's HS256 token as the real TokenFilter does and refuses what the real controllers refuse. The menus it returns are its decision;
the tests check that the console draws exactly them.
"""
from __future__ import annotations

import base64
import hashlib
import hmac
import json
import secrets
import time

import httpx

SECRET = "test-token-secret-0123456789abcdef-xyz"
PROFILES = {
    "priya": {"username": "priya", "displayName": "Priya Raman", "kind": "USER", "roles": ["reader"], "powers": ["content.read"],
              "admin": False, "mustChangePassword": False},
    "root": {"username": "root", "displayName": "Platform Admin", "kind": "USER", "roles": ["library-admin"],
             "powers": ["acl.manage", "role.assign"], "admin": True, "mustChangePassword": False},
}
PASSWORDS = {"priya": "priya-long-password", "root": "root-long-password!"}
LIBRARY = {"label": "Library", "items": [{"href": "/stacks", "icon": "library", "label": "Stacks", "note": "Browse", "separator": False},
                                         {"separator": True},
                                         {"href": "/time-machine", "icon": "time", "label": "Time Machine", "note": "As of any date", "separator": False}]}
ADMIN = {"label": "Admin", "items": [{"href": "/admin/access", "icon": "shield", "label": "Access explorer", "note": "", "separator": False}]}
TILE = {"href": "/rooms", "icon": "room", "title": "Reading Rooms", "text": "Pick up where you left off."}


def _unb64(s: str) -> bytes:
    return base64.urlsafe_b64decode(s + "=" * (-len(s) % 4))


class FakeSuciServer:
    def __init__(self, node: str = "suci-1"):
        self.node = node
        self.sessions: dict[str, str] = {}
        self.up = True
        self.calls: list[str] = []
        self.console_rows: dict[str, str] = {}

    def transport(self) -> httpx.MockTransport:
        return httpx.MockTransport(self.handle)

    def _claims(self, req: httpx.Request) -> dict | None:
        h = req.headers.get("Authorization", "")
        if not h.startswith("Bearer "):
            return None
        head, body, sig = h[7:].split(".")
        good = base64.urlsafe_b64encode(hmac.new(SECRET.encode(), f"{head}.{body}".encode(), hashlib.sha256).digest()).rstrip(b"=").decode()
        if not hmac.compare_digest(sig, good):
            return None
        c = json.loads(_unb64(body))
        return c if c["exp"] > time.time() else None

    def handle(self, req: httpx.Request) -> httpx.Response:
        if not self.up:
            raise httpx.ConnectError("down", request=req)
        path, method = req.url.path, req.method
        self.calls.append(f"{method} {path}")
        hdr = {"Suci-Node": self.node, "Suci-Cluster-Epoch": "1"}
        if path == "/api/v1/cluster":
            return httpx.Response(200, json={"epoch": 1, "members": [{"node_id": self.node, "address": str(req.url.copy_with(path=""))}]}, headers=hdr)
        claims = self._claims(req)
        if claims is None:
            return httpx.Response(401, json={"code": "SUC-1001", "detail": "a valid token is required"}, headers=hdr)
        service = "service" in claims["roles"]
        body = json.loads(req.content or b"{}")

        def refuse(status, code, detail):
            return httpx.Response(status, json={"code": code, "detail": detail}, headers=hdr)

        if path == "/api/v1/console/settings":
            return httpx.Response(200, json=self.console_rows, headers=hdr) if service else refuse(403, "SUC-1003", "service only")
        if path.startswith("/api/v1/auth") and not service:
            return refuse(403, "SUC-1003", "only the console's service identity may do this")
        if path == "/api/v1/auth/login":
            if PASSWORDS.get(body.get("username")) != body.get("password"):
                return refuse(401, "SUC-1001", "the name or the password is wrong")
            return httpx.Response(200, json=PROFILES[body["username"]], headers=hdr)
        if path == "/api/v1/auth/sessions" and method == "POST":
            sid = secrets.token_urlsafe(32)
            self.sessions[sid] = body["username"]
            u = PROFILES[body["username"]]
            return httpx.Response(201, json={"id": sid, "expiresAt": "2099-01-01T00:00:00Z", "user": u, "admin": u["admin"]}, headers=hdr)
        if path.startswith("/api/v1/auth/sessions/"):
            sid = path.rsplit("/", 1)[1]
            if method == "DELETE":
                self.sessions.pop(sid, None)
                return httpx.Response(204, headers=hdr)
            if sid not in self.sessions:
                return refuse(401, "SUC-1001", "session ended: sign in again")
            u = PROFILES[self.sessions[sid]]
            return httpx.Response(200, json={"id": None, "expiresAt": "2099-01-01T00:00:00Z", "user": u, "admin": u["admin"]}, headers=hdr)
        if service:
            return refuse(401, "SUC-1001", "sign in first")
        u = PROFILES.get(claims["sub"])
        if path == "/api/v1/me":
            return httpx.Response(200, json=u, headers=hdr)
        if path == "/api/v1/shell":
            menus = ([LIBRARY] if "content.read" in u["powers"] else []) + ([ADMIN] if u["admin"] else [])
            tiles = [TILE] if "content.read" in u["powers"] else []
            return httpx.Response(200, json={"user": u, "admin": u["admin"], "menus": menus, "tiles": tiles}, headers=hdr)
        return refuse(404, "SUC-1004", "no such endpoint")
