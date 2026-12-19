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
    "root": {"username": "root", "displayName": "Platform Admin", "kind": "USER", "roles": ["admin"],
             "powers": ["acl.manage", "role.assign"], "admin": True, "mustChangePassword": False},
}
PASSWORDS = {"priya": "priya-long-password", "root": "root-long-password!"}
LIBRARY = {"label": "Library", "items": [{"href": "/stacks", "icon": "library", "label": "Stacks", "note": "Browse", "separator": False},
                                         {"separator": True},
                                         {"href": "/time-machine", "icon": "time", "label": "Time Machine", "note": "As of any date", "separator": False, "planned": "S14"}]}
ADMIN = {"label": "Admin", "items": [{"href": "/admin/access", "icon": "shield", "label": "Access explorer", "note": "Who can see what", "separator": False, "planned": "S17"}]}
TILE = {"href": "/rooms", "icon": "room", "title": "Reading Rooms", "text": "Pick up where you left off.", "planned": "S14"}


def _unb64(s: str) -> bytes:
    return base64.urlsafe_b64decode(s + "=" * (-len(s) % 4))


class FakeSuciServer:
    def __init__(self, node: str = "suci-1"):
        self.node = node
        self.sessions: dict[str, str] = {}
        self.up = True
        self.calls: list[str] = []
        self.console_rows: dict[str, str] = {}
        self.granted: list[dict] = []
        self.oidc = True
        self.oidc_states: dict[str, str] = {}
        self.oidc_started = 0
        self.ended: list[str] = []
        self.requests: list[dict] = [{"changeId": "c-7", "principal": "nina", "role": "reader", "scope": "ou=Risk,o=Bank", "proposedBy": "nina",
                                      "proposedAt": "2027-03-01T00:00:00Z", "reason": "to read the Risk policies"}]
        self.holders: list[dict] = [
            {"assignmentId": "a-1", "principal": "ted", "displayName": "Ted", "role": "writer", "level": "NODE", "scope": "ou=Risk,o=Bank",
             "relation": "HERE", "validFrom": "2027-01-01T00:00:00Z", "grantedBy": "root"},
            {"assignmentId": "a-2", "principal": "root", "displayName": "Platform Admin", "role": "admin", "level": "NODE", "scope": "o=Bank",
             "relation": "INHERITED", "validFrom": "2027-01-01T00:00:00Z", "grantedBy": "setup"}]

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
        if path == "/api/v1/auth/methods":
            return httpx.Response(200, json={"password": True, "oidc": {"label": "Test Entra ID"} if self.oidc else None}, headers=hdr)
        if path == "/api/v1/auth/oidc/start":
            self.oidc_started += 1
            state = f"st-{self.oidc_started}"
            self.oidc_states[state] = body.get("returnTo", "/home")
            return httpx.Response(200, json={"authorizeUrl": f"https://idp.example/authorize?state={state}", "state": state}, headers=hdr)
        if path == "/api/v1/auth/oidc/finish":
            back = self.oidc_states.pop(body.get("state"), None)
            if back is None:
                return refuse(401, "SUC-1001", "this sign-in has expired or was already used: start again")
            if body.get("code") == "stranger":
                return refuse(403, "SUC-1003", "you are not known to Sūci yet: ask an administrator to add you (your provider id: x-9)")
            return httpx.Response(200, json={"user": PROFILES["priya"], "returnTo": back}, headers=hdr)
        if False:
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
        if path.startswith("/api/v1/admin/"):
            return self.admin(req, method, path, claims["sub"], body, refuse, hdr)
        return refuse(404, "SUC-1004", "no such endpoint")

    # ------------------------------------------------------------------------------------------------------------------- admin
    def admin(self, req, method, path, user, body, refuse, hdr):
        """Only root administers here (admin at o=Bank); the four-eyes rule is the server's, as on the real one."""
        if user != "root":
            return refuse(403, "SUC-1003", "this needs role.assign over o=Bank")
        q = dict(req.url.params)
        ok = lambda data, status=200: httpx.Response(status, json=data, headers=hdr)
        if path == "/api/v1/admin/directory":
            under = q.get("under", "o=Bank")
            return ok([{"callNumber": under, "type": "WING" if under != "o=Bank" else "LIBRARY", "name": under.split(",")[0].split("=")[1], "children": 1,
                        "editions": 0, "latestVersion": None},
                       {"callNumber": "cn=Credit Policy," + under, "type": "VOLUME", "name": "Credit Policy", "children": 0, "editions": 3,
                        "latestVersion": 3, "latestCommittedAt": "2027-02-01T00:00:00Z", "effectiveAt": "2099-01-01T00:00:00Z", "expiresAt": None,
                        "protection": "ENVELOPE", "classification": "CONFIDENTIAL"}])
        if path == "/api/v1/admin/roles" and method == "GET":
            return ok({"at": q.get("at"), "holders": self.holders, "requests": self.requests,
                       "roles": [{"id": "reader", "name": "Reader", "level": "NODE", "description": "Reads", "permissions": ["content.read"]},
                                 {"id": "admin", "name": "Administrator", "level": "NODE", "description": "Manages", "permissions": ["role.assign"]},
                                 {"id": "system-admin", "name": "System Administrator", "level": "PLATFORM", "description": "All", "permissions": ["*"]}],
                       "you": {"user": user, "grantPlatform": False, "approve": True}})
        if path == "/api/v1/admin/roles/assignments" and method == "POST":
            self.granted.append(body)
            if body["principal"] == user:
                return ok({"changeId": "c-1", "state": "PROPOSED"}, 202)
            if body["role"] == "system-admin":
                return refuse(403, "SUC-1003", "this needs role.manage over the installation")
            return ok({"assignmentId": "a-9", "state": "ASSIGNED"}, 201)
        if path.endswith("/approve"):
            return ok({"state": "APPLIED"})
        if path.endswith("/end"):
            self.ended.append(path.split("/")[-2])
            return ok({"state": "ENDED"})
        if path == "/api/v1/admin/audit":
            lines = [{"at": "2027-03-01T10:00:00Z", "principal": "sys", "action": "content.read", "target": "cn=Board Minutes,o=Bank",
                      "outcome": "ALLOWED", "privileged": True, "node": "suci-1"},
                     {"at": "2027-03-01T09:00:00Z", "principal": "priya", "action": "content.read", "target": "cn=Credit Policy,o=Bank",
                      "outcome": "ALLOWED", "privileged": False, "node": "suci-1"}]
            only = q.get("privileged") == "true"
            return ok({"lines": [l for l in lines if l["privileged"] or not only], "privilegedCount": 1})
        return refuse(404, "SUC-1004", "no such endpoint")
