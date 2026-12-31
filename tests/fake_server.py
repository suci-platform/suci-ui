# Copyright (c) 2026 Ashutosh Sinha. All rights reserved. Sūci UI. Proprietary: see LICENSE.
"""A stand-in for Sūci Server's REST API (the endpoints the console uses), answering through httpx.MockTransport: it checks the
console's HS256 token as the real TokenFilter does and refuses what the real controllers refuse. The menus it returns are its decision;
the tests check that the console draws exactly them.
"""
from __future__ import annotations

from tests.fake_governance import governance_door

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
             "powers": ["acl.manage", "directory.manage", "llm.manage", "role.assign"], "admin": True, "mustChangePassword": False},
}
PASSWORDS = {"priya": "priya-long-password", "root": "root-long-password!"}
LIBRARY = {"label": "Library", "items": [{"href": "/stacks", "icon": "library", "label": "Stacks", "note": "Browse", "separator": False},
                                         {"separator": True},
                                         {"href": "/shelves", "icon": "shelf", "label": "Shelves", "note": "Focus groups", "separator": False},
                                         {"href": "/search", "icon": "search", "label": "Search", "note": "Find passages", "separator": False},
                                         {"href": "/receipts", "icon": "receipt", "label": "Answer Receipts", "note": "Verify and replay", "separator": False, "planned": "S19"}]}
ADMIN = {"label": "Admin", "items": [{"href": "/admin/access", "icon": "shield", "label": "Access explorer", "note": "Who can see what", "separator": False}]}
TILE = {"href": "/rooms", "icon": "room", "title": "Reading Rooms", "text": "Pick up where you left off."}
LATER = {"href": "/obligations", "icon": "scale", "title": "Obligations", "text": "Regulation-as-Code.", "planned": "S22"}


def _unb64(s: str) -> bytes:
    return base64.urlsafe_b64decode(s + "=" * (-len(s) % 4))


class FakeSuciServer:
    elevated = ()                               # who reads under break-glass or a crossing now (S17)

    def __init__(self, node: str = "suci-1"):
        self.node = node
        self.sessions: dict[str, str] = {}
        self.embed_calls: list[dict] = []
        self.up = True
        self.calls: list[str] = []
        self.console_rows: dict[str, str] = {}
        self.granted: list[dict] = []
        self.oidc = True
        self.demo = False                                 # S18: the server runs under the demo mark
        self.uploads: list[dict] = []
        self.made: list[dict] = []
        self.people_db = {"ted": {"id": "ted", "kind": "USER", "name": "Ted", "library": "o=Bank", "active": True, "lastSignIn": None},
                          "risk-bot": {"id": "risk-bot", "kind": "AGENT", "name": "Risk assistant", "library": "o=Bank", "active": True, "lastSignIn": None},
                          "risk-team": {"id": "risk-team", "kind": "GROUP", "name": "Risk team", "library": "o=Bank", "active": True, "lastSignIn": None}}
        self.members = {"risk-team": ["ted"]}
        self.keys: dict[str, list[dict]] = {}
        self.oidc_states: dict[str, str] = {}
        self.oidc_started = 0
        self.ended: list[str] = []
        self.requests: list[dict] = [{"changeId": "c-7", "principal": "nina", "role": "reader", "scope": "ou=Risk,o=Bank", "proposedBy": "nina",
                                      "proposedAt": "2027-03-01T00:00:00Z", "reason": "to read the Risk policies"}]
        self.onto_calls: list[dict] = []
        self.editions_db: dict[str, dict] = {}
        self.bindings: dict[str, list[dict]] = {}        # Call Number -> its own current bindings
        for v in ("1.0.0", "2.0.0"):
            self.add_edition(f"https://onto.example/risk/{v}", v, owl=f"# risk {v}\n<x> rdfs:label \"<script>alert(1)</script>\" .")
        self.bind_at("o=Bank", "https://onto.example/risk", "https://onto.example/risk/1.0.0")
        self.hold_calls: list[dict] = []
        self._init_graph()
        self._init_search()
        self._init_changes()
        self._init_feed_exam()
        self._init_shelves()
        self._init_rooms()
        self._init_ripple()
        self.hold_flags: dict | None = None             # None: the reviewer may do everything; a test can set the `you` flags it wants
        self.holds_db: dict[str, dict] = {
            "h-1": self.make_hold("h-1", "Credit Policy 3", acquirer="ted", report="@prefix sh: <http://www.w3.org/ns/shacl#> .\n[] sh:resultMessage \"owner is missing\" ."),
            "h-2": self.make_hold("h-2", "Credit Policy 4", acquirer="root", violations=1)}
        self.holders: list[dict] = [
            {"assignmentId": "a-1", "principal": "ted", "displayName": "Ted", "role": "writer", "level": "NODE", "scope": "ou=Risk,o=Bank",
             "relation": "HERE", "validFrom": "2027-01-01T00:00:00Z", "grantedBy": "root"},
            {"assignmentId": "a-2", "principal": "root", "displayName": "Platform Admin", "role": "admin", "level": "NODE", "scope": "o=Bank",
             "relation": "INHERITED", "validFrom": "2027-01-01T00:00:00Z", "grantedBy": "setup"}]

    VOL = "cn=Credit Policy,ou=Risk,o=Bank"

    def make_hold(self, hold_id, edition, acquirer, violations=2, report="# report"):
        import hashlib as _h
        return {"holdId": hold_id, "volume": self.VOL, "volumeName": "Credit Policy", "edition": edition, "reason": "SHACL", "violations": violations,
                "heldAt": "2027-03-02T09:30:00Z", "acquirer": acquirer, "report": report, "reportSha256": _h.sha256(report.encode()).hexdigest(),
                "bindings": [{"ontologyIri": "https://onto.example/risk", "versionIri": "https://onto.example/risk/1.0.0", "version": "1.0.0"}],
                "resolution": None}

    def holdshelf(self, req, method, path, user, body, refuse, hdr):
        ok = lambda data, status=200: httpx.Response(status, json=data, headers=hdr)
        if user != "root":
            return refuse(403, "SUC-1003", "this needs holdshelf.review")
        flags = self.hold_flags if self.hold_flags is not None else {"revalidate": True, "release": True}
        open_ = lambda: [h for h in self.holds_db.values() if not h["resolution"]]
        view = lambda h: {k: v for k, v in h.items() if k != "acquirer"} | {"you": flags if not h["resolution"] else {"revalidate": False, "release": False}}
        if path == "/api/v1/holdshelf" and method == "GET":
            under = req.url.params.get("under")
            if under not in self.NODES:
                return refuse(404, "SUC-1004", f"there is no node {under}")
            return ok({"holds": [{k: v for k, v in view(h).items() if k not in ("report",)} for h in open_() if h["volume"].endswith(under)], "you": flags})
        parts = path.split("/")                          # '', api, v1, holdshelf, id[, action]
        h = self.holds_db.get(parts[4]) if len(parts) > 4 else None
        if not h:
            return refuse(404, "SUC-1004", "there is no such hold")
        if method == "GET":
            return ok(view(h))
        if h["resolution"]:
            return refuse(409, "SUC-1009", "this hold is resolved already")
        action = parts[5]
        self.hold_calls.append({"id": h["holdId"], "action": action, "body": body})
        if action == "revalidate":
            if h["holdId"] == "h-2":
                return ok({"resolution": None, "violations": 1, "reportSha256": h["reportSha256"]})
            h["resolution"] = "REVALIDATED"
            h.update(resolvedAt="2027-03-03T10:00:00Z", resolvedBy=user, note=None)
            return ok({"resolution": "REVALIDATED"})
        if len((body.get("reason") or "").strip()) < 10:
            return refuse(400, "SUC-1000", "the reason must be at least 10 characters")
        if action == "release" and h["acquirer"] == user:
            return refuse(403, "SUC-1003", "you uploaded this Edition, so someone else must release it")
        h["resolution"] = "RELEASED" if action == "release" else "WITHDRAWN"
        h.update(resolvedAt="2027-03-03T10:00:00Z", resolvedBy=user, note=body.get("reason"))
        return ok({"resolution": h["resolution"]})

    # ------------------------------------------------------------------------------------------- the Time Machine and Reading Rooms (S14)
    def _init_rooms(self):
        """`librarian` is the server's status for a server without one (404 or 501); `rooms_api` likewise for the rooms list."""
        self.librarian, self.rooms_api, self.ask_error, self.as_of_busy = None, True, None, False
        self.asked: list[dict] = []
        self.as_of_calls: list[tuple] = []
        cite = {"edition": "cn=Credit Policy,ou=Risk,o=Bank@2", "cardId": "c2", "ordinal": 0, "span": "char=4,30", "quote": "limits are reviewed yearly"}
        self.answer = {"answerId": "a-1", "result": "ANSWERED", "validAt": "2027-03-01T00:00:00Z", "knownAt": "2027-03-02T00:00:00Z",
                       "sentences": [{"text": "Limits are reviewed <b>yearly</b> [link](http://evil).", "cites": [cite]}],
                       "passages": [{"cardId": "c2", "title": "Credit <Policy>", "used": True, "injectionSuspect": True, "via": [f"{self.EX}n2"],
                                     "chunk": {"heading": "Limits", "snippet": "The limits are reviewed yearly.", "highlights": [[4, 10]]}},
                                    {"cardId": "c1", "title": "Old", "used": False, "chunk": {"snippet": "<img src=x>"}}]}

    def rooms_door(self, req, method, path, user, body, refuse, hdr):
        ok = lambda data, status=200: httpx.Response(status, json=data, headers=hdr)
        parts = path.split("/")[4:]                       # after /api/v1/reading-rooms
        if not parts:
            if not self.rooms_api:
                return refuse(404, "SUC-1004", "no such endpoint")
            return ok({"rooms": [{"shelfId": "sh-risk", "name": "Model Risk room", "home": "ou=Risk,o=Bank"}], "cursor": "r2"})
        if self.librarian:
            return refuse(self.librarian, "SUC-1004", "no Librarian here")
        if parts[0] not in self.shelves_db:
            return refuse(404, "SUC-1004", f"There is no shelf {parts[0]}.")
        if method == "GET":
            return refuse(405, "SUC-1000", "method not allowed")
        self.asked.append({"shelf": parts[0], **body})
        if self.ask_error:
            return refuse(*self.ask_error)
        if "nothing" in body["question"]:
            return ok({"result": "NO_SUPPORT", "message": "The Librarian found nothing you may read on this Shelf that answers that.",
                       "sentences": [], "passages": []})
        return ok(self.answer)

    def time_door(self, req, path, refuse, hdr):
        """Ticks and the Edition door. "c-gone" is withdrawn or hidden: the one 404."""
        q = dict(req.url.params)
        if path.endswith("/ticks"):
            if "Credit Policy" not in path:
                return refuse(404, "SUC-1004", "there is no volume")
            return httpx.Response(200, json={"volume": "v", "marks": [{"at": "2027-01-01T00:00:00.123456Z", "version": 1},
                                                                      {"at": "2027-02-01T00:00:00Z", "version": 2}], "truncated": True}, headers=hdr)
        card = path.split("/")[4]
        self.as_of_calls.append((card, q))
        if card == "c-gone":
            return refuse(404, "SUC-1004", "there is no such Edition")
        kind = "application/pdf" if card == "c-pdf" else "text/markdown"
        body = b"%PDF-1.7" if card == "c-pdf" else b"# H\nThe limits are reviewed yearly. <script>alert(9)</script>"
        return httpx.Response(200, content=body, headers={**hdr, "Content-Type": kind, "Suci-Edition": "cn=Credit Policy,ou=Risk,o=Bank@2",
                                                          "Content-Disposition": "attachment; filename=policy.md"})

    # ------------------------------------------------------------------------------------------------------------------ shelves (S13)
    def _init_shelves(self):
        """priya edits her Study Table and only views the Risk Shelf; "sh-hidden" is nobody's to see; root edits the Risk Shelf."""
        self.shelf_calls: list[dict] = []
        base = {"state": "ACTIVE", "version": 1, "expiresAt": None, "rule": None, "nodes": [], "etag": '"e1"'}
        self.shelves_db = {
            "sh-risk": {**base, "id": "sh-risk", "kind": "SHELF", "home": "ou=Risk,o=Bank", "owner": "root", "name": "Model Risk",
                        "description": "<script>alert(3)</script>", "mode": "HYBRID", "rule": '{"under":["ou=Risk,o=Bank"]}',
                        "nodes": [{"callNumber": self.VOL, "effect": "EXCLUDE", "pinnedEditionNo": None}]},
            "sh-mine": {**base, "id": "sh-mine", "kind": "STUDY_TABLE", "home": None, "owner": "priya", "name": "My reading", "description": None,
                        "mode": "STATIC", "expiresAt": "2027-04-01T00:00:00Z"}}

    def shelves(self, req, method, path, user, body, refuse, hdr):
        ok = lambda data, status=200: httpx.Response(status, json=data, headers=hdr)
        done = lambda: httpx.Response(204, headers=hdr)
        params = dict(req.url.params)
        parts = path.split("/")[4:]                       # after /api/v1/shelves
        self.shelf_calls.append({"method": method, "parts": parts, "params": params, "body": body, "ifMatch": req.headers.get("If-Match")})

        def view(s):
            editable = s["owner"] == user or user == "root"
            return s | {"editable": editable, "rule": s["rule"] if editable else None, "nodes": s["nodes"] if editable else None}
        member = {"callNumber": self.VOL, "title": "Credit Policy", "editionNo": 3, "cardId": "k-3", "via": "RULE"}
        if parts[:1] == ["rules"]:
            if "Secret" in body["rule"]:
                return refuse(404, "SUC-1004", "There is no node ou=Secret,o=Bank.")
            return ok({"rule": body["rule"]} if parts[1] == "validate" else {"members": [member]})
        if not parts:
            if method == "POST":
                if body.get("home") == "ou=Secret,o=Bank":
                    return refuse(404, "SUC-1004", "There is no node ou=Secret,o=Bank.")
                new = {**self.shelves_db["sh-mine"], "id": "sh-new", "owner": user, "kind": body["kind"], "name": body["name"]}
                self.shelves_db["sh-new"] = new
                return ok(view(new), 201)
            rows = [view(s) for s in self.shelves_db.values() if params.get("kind") in (None, s["kind"])]
            return ok({"shelves": rows, "cursor": None if params.get("cursor") else "page2"})
        s = self.shelves_db.get(parts[0])
        if not s:
            return refuse(404, "SUC-1004", f"There is no shelf {parts[0]}.")
        v = view(s)
        if method == "GET" and len(parts) == 1:
            return ok(v)
        if method == "GET":
            return ok({"members": [] if params.get("cursor") else [member], "cursor": None if params.get("cursor") else "m2"})
        if not v["editable"]:
            return refuse(403, "SUC-1003", "Editing this shelf needs content.curate at its home or an EDIT share.")
        if method == "PATCH":
            return ok(v) if req.headers.get("If-Match") == s["etag"] else refuse(409, "SUC-1009", "The shelf changed since it was read.")
        if len(parts) == 1:
            del self.shelves_db[parts[0]]
            return done()
        if parts[1] == "members":
            node = body.get("members", [{}])[0].get("node") or params.get("node")
            return refuse(404, "SUC-1004", f"There is no node {node}.") if "Secret" in node else done()
        if parts[1] == "shares":
            if method == "DELETE":
                return done()
            if body["role"] == "VIEW":
                return ok({"state": "SHARED"})
            return ok({"changeId": "chg-share", "state": "PROPOSED", "reason": "An EDIT share needs approval."}, 202)
        return ok({"changeId": "chg-move", "state": "PROPOSED", "reason": "needs approval"}, 202)

    # ------------------------------------------------------------------------------------------------- change feed, cards, exams (S12)
    def _init_feed_exam(self):
        self.feed_calls: list[dict] = []
        self.feed_closed: list[str] = []
        self.report_readable = True
        doc = {"intendedUse": "Search <script>alert(1)</script>", "riskTier": "LOW", "owner": "Model Risk"}
        card = lambda n, state: {"cardId": f"card-{n}", "model": "e5-small", "version": n, "kind": "EMBED", "state": state, "cardSha256": str(n) * 64,
                                 "createdBy": "nina", "createdAt": "2027-03-01T00:00:00Z", "card": doc}
        self.cards_db = {"card-1": card(1, "RETIRED"), "card-2": card(2, "PROPOSED")}
        self.run_db = {"runId": "run-1", "examId": "search-basic", "examVersion": "1", "kind": "SEARCH", "state": "PASSED", "startedBy": "nina",
                       "cardId": "card-2", "queuedAt": "2027-03-01T00:00:00Z", "finishedAt": "2027-03-01T01:00:00Z"}
        self.changes_db["chg-card"] = {**next(iter(self.changes_db.values())), "changeId": "chg-card", "kind": "model.card.approve", "state": "PROPOSED",
                                       "diff": {"before": {"state": "PROPOSED"},
                                                "after": {"state": "APPROVED", "model": "e5-small", "version": 2, "cardSha256": "2" * 64}}}

    def feed(self, method, params, user, refuse, hdr):
        if method == "DELETE":
            self.feed_closed.append(params["cursor"])
            return httpx.Response(204, headers=hdr)
        self.feed_calls.append(params)
        if params.get("under") == "ou=Secret,o=Bank":
            return refuse(404, "SUC-1004", "There is no node ou=Secret,o=Bank.")
        if params.get("cursor") == "closed":
            return refuse(410, "SUC-1010", "This feed was closed: start a new one.")
        if params.get("cursor"):
            return httpx.Response(200, json={"events": [], "cursor": "c2"}, headers=hdr)
        vol = {"kind": "volume.edition.changed", "callNumber": self.VOL}
        return httpx.Response(200, json={"events": [{**vol, "eventId": "1", "at": "2027-03-01T10:00:00Z", "from": 1, "to": 2},
                                                    {**vol, "eventId": "2", "at": "2027-03-02T10:00:00Z", "from": 2, "to": None}], "cursor": "c1"}, headers=hdr)

    def exams(self, path, params, user, refuse, hdr):
        ok = lambda data: httpx.Response(200, json=data, headers=hdr)
        if user != "root":
            return refuse(403, "SUC-1003", "Model cards need model.approve, exam.run or audit.read over the whole installation.")
        parts = path.split("/")[3:]                       # after /api/v1
        if parts[:2] == ["models", "cards"]:
            if len(parts) == 2:
                return ok({"cards": [c for c in self.cards_db.values() if params.get("model") in (None, c["model"])]})
            c = self.cards_db.get(parts[2])
            if not c:
                return refuse(404, "SUC-1004", f"There is no model card {parts[2]}.")
            if len(parts) == 4:
                return ok({"cards": list(self.cards_db.values())})
            return ok({**c, "examRuns": [self.run_db] if parts[2] == "card-2" else []})
        if len(parts) == 2:
            return ok({"runs": [self.run_db]})
        if parts[2] != self.run_db["runId"]:
            return refuse(404, "SUC-1004", f"There is no exam run {parts[2]}.")
        if len(parts) == 3:
            return ok(self.run_db)
        if not self.report_readable:
            return refuse(404, "SUC-1004", "There is no report of this run that you may read.")
        return ok({**self.run_db, "markdown": "# Report", "reportSha256": "a" * 64, "signedBy": "node-1", "signingKeyId": "k-1", "algorithms": "ML-DSA-65+Ed25519"})

    # ----------------------------------------------------------------------------------------------------------- search and access (S11)
    def _init_search(self):
        self.search_calls: list[dict] = []
        self.access_calls: list[tuple[str, dict]] = []
        self.index_calls: list[dict] = []
        self.search_off: set[str] = set()
        self.search_hits = 3                              # how many passages a plain search finds

    def search(self, body, user, refuse, hdr):
        self.search_calls.append(body)
        q = body.get("query", "")
        if q == "BUSY":
            return refuse(429, "SUC-1029", "You have 4 searches running already.")
        if body.get("under") == "cn=Nope,o=Bank":
            return refuse(404, "SUC-1004", "there is no node cn=Nope,o=Bank")
        if "NOTHING" in q:
            hits = []
        else:
            hits = [{"edition": "ou=Risk,o=Bank@1" if i < 2 else "ou=Risk,o=Bank/b@3", "cardId": "card-1" if i < 2 else "card-2", "volume": "cn=Policy,ou=Risk,o=Bank",
                     "volumeName": "Credit policy", "version": 1, "title": "<b>Credit</b> policy" if i == 0 else "Other policy",
                     "chunk": {"ordinal": i, "heading": "<img src=x onerror=alert(1)>" if i == 0 else f"Heading {i}",
                               "snippet": "a <script>alert(1)</script> limit of \U0001F600 credit" if i == 0 else "credit limits apply",
                               "highlights": [[40, 46]] if i == 0 else [[0, 6]]}} for i in range(self.search_hits)]
            if hits and body.get("ranks", True):
                hits[1]["ranks"] = {"lexical": 2, "vector": 5}
        return httpx.Response(200, json={"hits": hits, "truncated": "MANY" in q, "validAt": "2027-03-01T00:00:00Z", "knownAt": "2027-03-01T00:00:00Z"}, headers=hdr)

    def indexing(self, method, params, body, user, refuse, hdr):
        ok = lambda data, status=200: httpx.Response(status, json=data, headers=hdr)
        node = params.get("node") if method == "GET" else body.get("node")
        if node not in self.NODES:
            return refuse(404, "SUC-1004", f"There is no node {node}.")
        if user != "root":
            return refuse(403, "SUC-1003", f"Managing what is indexed needs search.manage over {node}.")
        if method == "GET":
            return ok({"node": node, "indexed": node not in self.search_off, "offHere": node in self.search_off})
        self.index_calls.append(body)
        if body["indexed"]:
            return ok({"node": node, "changeId": "c-9", "kind": "search.on", "state": "PROPOSED"}, 202)
        self.search_off.add(node)
        return ok({"node": node, "indexed": False, "state": "APPLIED"})

    def access(self, question, params, user, refuse, hdr):
        self.access_calls.append((question, params))
        if user != "root":
            return refuse(403, "SUC-1003", "Explaining access needs access.explain over " + params.get("node", "the installation") + ".")
        if params.get("node") == "cn=Nope,o=Bank":
            return refuse(404, "SUC-1004", "There is no node cn=Nope,o=Bank.")
        line = {"via": "GROUP", "groupPath": ["Risk team", "Credit readers"], "aclEventId": "e-1", "atNode": "ou=Risk,o=Bank", "effect": "ALLOW", "permission": "READ",
                "purpose": "<i>audit</i>", "validFrom": "2027-01-01T00:00:00Z", "validTo": None, "grantedBy": "root", "changeId": None}
        head = {"permission": params.get("permission", "READ"), "validAt": "2027-03-01T00:00:00Z", "knownAt": "2027-03-01T00:00:00Z"}
        if question == "why":
            deny = {**line, "via": "DIRECT", "groupPath": [], "effect": "DENY", "atNode": "ou=Risk,o=Bank"}
            return httpx.Response(200, json={**head, "principal": params["principal"], "principalActive": True, "node": params.get("node", "ou=Risk,o=Bank"),
                                             "decision": "DENIED" if params["principal"] == "mallory" else "ALLOWED",
                                             "chains": [deny, line] if params["principal"] == "mallory" else [line], "deniedBy": deny if params["principal"] == "mallory" else None}, headers=hdr)
        if question == "who":
            rows = [{"principal": "risk-team", "name": "Risk team", "kind": "GROUP", "active": True, "expandable": not params.get("group"), "chains": [line]}]
            if params.get("group"):
                rows = [{"principal": "ted", "name": "Ted <b>", "kind": "USER", "active": True, "expandable": False, "chains": [{**line, "via": "GROUP", "groupPath": ["risk-team"]}]}]
            return httpx.Response(200, json={**head, "node": params["node"], "holders": rows, "next": None}, headers=hdr)
        return httpx.Response(200, json={**head, "principal": params.get("principal") or user, "principalActive": True,
                                         "allowed": [{"node": "ou=Risk,o=Bank", "chains": [line]}], "denied": [{"node": "ou=Secret,o=Bank", "chains": [{**line, "effect": "DENY", "atNode": "ou=Secret,o=Bank"}]}], "next": None}, headers=hdr)

    # ------------------------------------------------------------------------------------------------------------- graph (S9)
    EX = "https://example.org/"

    def _init_graph(self):
        ex = self.EX
        self.graph_calls: list[dict] = []
        self.node_calls: list[dict] = []
        self.explore_calls: list[tuple] = []
        self.graph_rows = [{"s": {"type": "uri", "value": f"{ex}n{i}"}, "label": {"type": "literal", "value": f"Node {i}", "xml:lang": "en"}} for i in range(1, 6)]
        self.graph_rows[0]["label"] = {"type": "literal", "value": "<script>alert(1)</script>"}
        self.graph_rows[1]["label"] = {"type": "literal", "value": "42", "datatype": "http://www.w3.org/2001/XMLSchema#integer"}
        self.node_edges = [{"dir": "out", "predicate": "http://www.w3.org/2000/01/rdf-schema#seeAlso", "other": {"type": "uri", "value": f"{ex}n2"}, "graph": "urn:kg:editions/1"},
                           {"dir": "out", "predicate": f"{ex}note", "other": {"type": "literal", "value": "<b>hi</b>"}, "graph": "urn:kg:editions/1"},
                           {"dir": "in", "predicate": f"{ex}cites", "other": {"type": "uri", "value": f"{ex}n3"}, "graph": "urn:kg:editions/2"}]
        self.kgs_db = [{"slug": "risk", "iri": "urn:kg:domain/risk", "displayName": "Risk domain", "node": "ou=Risk,o=Bank", "routes": ["https://onto.example/risk"]}]

    def explorer(self, req, path, ok, refuse):
        """The explorer's two answers. A node outside the example namespace is a hidden one and a missing one alike: the one 404 sentence."""
        q = dict(req.url.params)
        self.explore_calls.append((path, q))
        iri = q.get("iri", "")
        if not iri.startswith(self.EX):
            return refuse(404, "SUC-1004", f"there is no node {iri}")
        if path.endswith("/neighbourhood"):
            if not 1 <= int(q.get("hops", 1)) <= 3 or not 1 <= int(q.get("limit", 500)) <= 2000:
                return refuse(400, "SUC-1000", "hops is between 1 and 3.")
            if iri.endswith("crowd"):
                return ok({"root": iri, "nodes": [{"iri": iri, "label": "Crowd <hub>", "types": [f"{self.EX}Hub"], "degreeInScope": 250}], "edges": [],
                           "groups": [{"groupId": "t:" + "QQ", "parent": iri, "type": f"{self.EX}Leaf", "count": 250}], "truncated": False, "next": None})
            return ok({"root": iri, "nodes": [{"iri": iri, "label": "Root <b>", "types": [f"{self.EX}Thing"], "degreeInScope": 2},
                                              {"iri": f"{self.EX}n2", "label": None, "types": [], "degreeInScope": 1},
                                              {"iri": f"{self.EX}n3", "label": "Three", "types": [f"{self.EX}Thing"], "degreeInScope": 1}],
                       "edges": [{"source": iri, "predicate": f"{self.EX}cites", "target": f"{self.EX}n2"}, {"source": f"{self.EX}n3", "predicate": f"{self.EX}cites", "target": iri}],
                       "groups": [], "truncated": q.get("limit") == "2", "next": None})
        if q.get("group") != "t:QQ":
            return refuse(404, "SUC-1004", f"there is no group {q.get('group')} under {iri}")
        cur = int(q.get("cursor", "o:0")[2:])
        lim = int(q.get("limit", 200))
        nodes = [{"iri": f"{self.EX}leaf{i}", "label": None, "types": [f"{self.EX}Leaf"], "degreeInScope": 1} for i in range(cur, min(250, cur + lim))]
        return ok({"root": iri, "groupId": "t:QQ", "count": 250, "nodes": nodes, "edges": [{"source": iri, "predicate": f"{self.EX}has", "target": n["iri"]} for n in nodes],
                   "truncated": False, "next": f"o:{cur + lim}" if cur + lim < 250 else None})

    def graph(self, req, method, path, user, body, refuse, hdr):
        ok = lambda data, status=200: httpx.Response(status, json=data, headers=hdr)
        if path == "/api/v1/graph/kgs":
            return ok({"kgs": self.kgs_db, "truncated": getattr(self, "kgs_truncated", False)})
        if path == "/api/v1/graph/node":
            iri = req.url.params.get("iri", "")
            self.node_calls.append(dict(req.url.params))
            if not iri.startswith(self.EX):
                return refuse(404, "SUC-1004", f"there is no node {iri}")
            cur = int(req.url.params.get("cursor") or 0)
            page_ = self.node_edges[cur:cur + 2]
            more = cur + 2 < len(self.node_edges)
            return ok({"node": {"iri": iri, "labels": ["Node <1>"], "types": [f"{self.EX}Thing"]}, "edges": page_, "next": str(cur + 2) if more else None,
                       "truncated": False})
        if path in ("/api/v1/graph/neighbourhood", "/api/v1/graph/expand"):
            return self.explorer(req, path, ok, refuse)
        if path != "/api/v1/graph/query" or method != "POST":
            return refuse(404, "SUC-1004", "no such endpoint")
        self.graph_calls.append(body)
        q = body.get("query", "")
        if body.get("graphs", "editions") not in ("editions", "domain", "all"):
            return refuse(400, "SUC-1000", "graphs must be editions, domain or all")
        if not 1 <= body.get("limit", 1000) <= 10000:
            return refuse(400, "SUC-1000", "limit must be between 1 and 10000")
        if not 1 <= body.get("timeoutMs", 10000) <= 30000:
            return refuse(400, "SUC-1000", "timeoutMs must be between 1 and 30000")
        if body.get("under") and body["under"] not in self.NODES:
            return refuse(404, "SUC-1004", f"there is no node {body['under']}")
        if "BAD" in q:
            return refuse(400, "SUC-1000", "this query does not parse: line 1, column 5")
        if "MINUS" in q:
            return refuse(400, "SUC-1000", "this operator is not supported: MINUS")
        if "BOOM" in q:
            return httpx.Response(500, json={"code": "SUC-5000", "detail": "the query failed; ask an administrator and quote the query id", "queryId": "q-77"}, headers=hdr)
        if "BUSY" in q:
            return refuse(429, "SUC-1029", "you already have 2 queries running: wait for one to finish")
        base = {"validAt": body.get("validAt") or "2027-03-01T00:00:00Z", "knownAt": "2027-03-01T00:00:00Z", "queryId": "q-1"}
        if q.lstrip().upper().startswith("ASK"):
            return ok({"head": {}, "boolean": "NONE" not in q} | base)
        rows = self.graph_rows if "EMPTY" not in q else []
        lim = min(body.get("limit", 1000), len(rows))
        cut = lim < len(rows)
        return ok({"head": {"vars": ["s", "label"]}, "results": {"bindings": rows[:lim]}, "truncated": cut or "DEEP" in q, "truncatedBy": "DEPTH" if "DEEP" in q else ("ROWS" if cut else None)} | base)

    # ------------------------------------------------------------------------------------------------------- hosted embedding (S15)
    ready_status = 200
    embedder = {"mode": "in-server", "state": "ready", "model": "multilingual-e5-small", "hosted": {"path": "hosted", "residency": "bank-cloud"}}
    admin_status: dict | None = None                     # None: the server has no /search/status yet

    def embedding(self, req, method, path, user, body, refuse, hdr):
        ok = lambda data, status=200: httpx.Response(status, json=data, headers=hdr)
        if path == "/api/v1/search/status":
            return ok(self.admin_status) if self.admin_status else refuse(404, "SUC-1004", "no such endpoint")
        if user != "root":
            return refuse(403, "SUC-1003", "this needs llm.manage")
        if method != "GET":
            self.embed_calls.append({"method": method, "path": path, "body": body})
        if path == "/api/v1/embed-policies":
            node = req.url.params.get("under") if method == "GET" else body.get("node")
            if "Secret" in node:
                return refuse(404, "SUC-1004", f"There is no node {node}.")
            if method == "GET":
                return ok({"node": node, "maxResidency": "local", "decidedAt": "above", "lockedAt": None, "note": "sealed stays local"})
            if body["maxResidency"] == "local":
                return ok({"state": "APPLIED"})
            return ok({"state": "PROPOSED", "changeId": "chg-policy"}, 202)
        if path == "/api/v1/search/models" and method == "GET":
            return ok({"models": [
                {"modelId": "e5-small", "kind": "file", "dimensions": 384, "sha256": "a" * 64, "inUse": True, "residency": "local", "host": None,
                 "passagesAllowed": 10, "covered": 10, "coveragePercent": 100, "tokensEstimated": 0, "passagesKeptInside": 0},
                {"modelId": "big<b>", "kind": "hosted", "dimensions": 1024, "sha256": "b" * 64, "inUse": False, "residency": "bank-cloud",
                 "host": "gw.bank.example", "passagesAllowed": 8, "covered": 4, "coveragePercent": 50, "tokensEstimated": 900, "passagesKeptInside": 2}]})
        if path.endswith("/drop-vectors"):
            return ok({"model": path.split("/")[-2], "dropped": 7, "more": True})
        if path.endswith("/use"):
            return refuse(409, "SUC-1009", "Only 50% of the passages have its vector.") if "big" in path else ok({"changeId": "chg-use"}, 202)
        return ok({"changeId": "chg-add", "state": "PROPOSED"}, 202)

    # ----------------------------------------------------------------------------------------------------- maker-checker (S9)
    def _init_changes(self):
        self.change_calls: list[dict] = []
        self.change_flags: dict | None = None            # None: the flags follow who proposed; a test can set the `you` flags it wants
        self.stale = False
        self.changes_db = {
            "c-1": {"changeId": "c-1", "kind": "role.assign", "summary": "Grant reader to nina", "proposer": "nina", "subject": "nina",
                    "scope": "ou=Risk,o=Bank", "state": "PROPOSED", "proposedAt": "2027-03-01T08:00:00Z", "expiresAt": "2027-03-08T00:00:00Z",
                    "diff": {"before": {"roles": []}, "after": {"roles": ["<script>alert(2)</script>"]}}},
            "c-2": {"changeId": "c-2", "kind": "setting.change", "summary": "Set retention", "proposer": "root", "subject": "retention",
                    "scope": "o=Bank", "state": "PROPOSED", "proposedAt": "2027-03-01T08:00:00Z", "expiresAt": "2027-03-08T00:00:00Z", "diff": {"before": {"days": 30}, "after": {"days": 90}}}}

    def changes(self, req, method, path, user, body, refuse, hdr):
        ok = lambda data, status=200: httpx.Response(status, json=data, headers=hdr)
        if user != "root":
            return refuse(403, "SUC-1003", "this needs change.approve")
        def view(c):
            you = self.change_flags if self.change_flags is not None else (
                {"approve": False, "reject": False, "withdraw": True} if c["proposer"] == user else {"approve": True, "reject": True, "withdraw": False})
            return c | {"you": you if c["state"] == "PROPOSED" else {"approve": False, "reject": False, "withdraw": False}}
        if path == "/api/v1/admin/changes":
            q = req.url.params
            rows = [c for c in self.changes_db.values() if (not q.get("state") or c["state"] == q["state"]) and (q.get("mine") != "true" or c["proposer"] == user)]
            return ok({"changes": [{k: v for k, v in view(c).items() if k != "diff"} for c in rows]})
        parts = path.split("/")                          # '', api, v1, admin, changes, id[, action]
        c = self.changes_db.get(parts[5])
        if not c:
            return refuse(404, "SUC-1004", "there is no such change")
        if method == "GET":
            return ok(view(c))
        action = parts[6]
        self.change_calls.append({"id": c["changeId"], "action": action, "body": body})
        if c["state"] != "PROPOSED":
            return refuse(409, "SUC-1009", "this change is no longer waiting")
        if not view(c)["you"].get(action):
            return refuse(403, "SUC-1003", "you may not " + action + " this change")
        if action == "approve" and self.stale:
            return refuse(409, "SUC-1009", "STALE: the access changed since this was proposed; propose it again")
        if action == "reject" and len((body.get("reason") or "").strip()) < 10:
            return refuse(400, "SUC-1000", "the reason must be at least 10 characters")
        c["state"] = {"approve": "APPLIED", "reject": "REJECTED", "withdraw": "WITHDRAWN"}[action]
        return ok({"state": c["state"]})

    def add_edition(self, version_iri, version, owl="", title="Risk ontology", by="root"):
        e = {"ontologyIri": version_iri.rsplit("/", 1)[0], "versionIri": version_iri, "version": version, "title": title, "publishedAt": "2027-03-01T10:00:00Z",
             "publishedBy": by, "sha256": {"linkml": "a" * 64, "owl": "b" * 64, "shacl": "c" * 64}, "owl": owl, "shacl": "# shapes", "linkml": "id: x",
             "signature": {"algorithms": ["ML-DSA-65", "Ed25519"], "verified": True}}
        self.editions_db[version_iri] = e
        return e

    def bind_at(self, cn, onto, version):
        self.bindings.setdefault(cn, [])[:] = [b for b in self.bindings.get(cn, []) if b["ontologyIri"] != onto] + [
            {"ontologyIri": onto, "versionIri": version, "validFrom": "2027-01-01T00:00:00Z", "validTo": None, "boundBy": "root", "boundAt": "2027-01-01T00:00:00Z"}]

    def _effective(self, cn):
        """Nearest binding wins, per ontology: this node's own, else its closest ancestor's (with where it came from)."""
        out: dict[str, dict] = {}
        chain = [cn]
        while "," in chain[-1]:
            chain.append(chain[-1].split(",", 1)[1])
        for node in reversed(chain):                    # root first, so nearer ones overwrite
            for b in self.bindings.get(node, []):
                out[b["ontologyIri"]] = {**b, "from": node}
        return list(out.values())

    def ontology(self, req, method, path, user, body, refuse, hdr):
        ok = lambda data, status=200: httpx.Response(status, json=data, headers=hdr)
        q = dict(req.url.params)
        may = user == "root"
        if path == "/api/v1/ontologies" and method == "GET":
            groups: dict[str, dict] = {}
            for e in reversed(list(self.editions_db.values())):
                g = groups.setdefault(e["ontologyIri"], {"ontologyIri": e["ontologyIri"], "title": e["title"], "editions": []})
                g["editions"].append({k: e[k] for k in ("versionIri", "version", "title", "publishedAt", "publishedBy", "sha256")})
            return ok({"ontologies": list(groups.values()), "you": {"publish": may}})
        if path == "/api/v1/ontologies" and method == "POST":
            if not may:
                return refuse(403, "SUC-1003", "this needs ontology.publish")
            self.onto_calls.append({"method": method, "body": req.content, "type": req.headers.get("Content-Type")})
            if len(req.content) > 8 * 1024 * 1024:
                return refuse(413, "SUC-1013", "the bundle is over 8 MiB")
            try:
                b = json.loads(req.content)
                iri = b["versionIri"]
            except (ValueError, KeyError, TypeError):
                return refuse(400, "SUC-1000", "the bundle is not a suci-ontology-bundle/1: versionIri is missing")
            old = self.editions_db.get(iri)
            if old and old["owl"] != b.get("owl"):
                return refuse(409, "SUC-1009", f"{iri} is published already with different content")
            if old:
                return ok(old)
            return ok(self.add_edition(iri, b.get("version", "?"), owl=b.get("owl", "")), 201)
        if path == "/api/v1/ontologies/edition":
            e = self.editions_db.get(q.get("versionIri"))
            return ok(e) if e else refuse(404, "SUC-1004", "there is no such Edition")
        # /api/v1/stacks/ontologies
        at = q.get("at") or body.get("at")
        if at not in self.NODES:
            return refuse(404, "SUC-1004", f"there is no node {at}")
        if method == "GET":
            return ok({"callNumber": at, "direct": self.bindings.get(at, []), "inherited": [b for b in self._effective(at) if b["from"] != at],
                       "effective": self._effective(at), "you": {"bind": may}})
        if not may:
            return refuse(403, "SUC-1003", f"this needs ontology.publish over {at}")
        self.onto_calls.append({"method": method, "path": path, "body": body, "query": q})
        if path.endswith("/preview"):
            cur = {b["ontologyIri"]: b for b in self._effective(at)}.get(body["ontologyIri"])
            return ok({"at": at, "action": body["action"], "ontologyIri": body["ontologyIri"], "versionIri": body.get("versionIri"),
                       "replaces": cur["versionIri"] if cur else None, "nodesAffected": 3, "volumesAffected": 1, "editionsAffected": 2,
                       "shadowedBelow": ["ou=Special,o=Bank"]})
        if method == "PUT":
            if body["versionIri"] not in self.editions_db:
                return refuse(404, "SUC-1004", f"there is no Edition {body['versionIri']}")
            self.bind_at(at, body["ontologyIri"], body["versionIri"])
            return ok(self.bindings[at][-1])
        if method == "DELETE":
            self.bindings[at] = [b for b in self.bindings.get(at, []) if b["ontologyIri"] != q["ontologyIri"]]
            return httpx.Response(204, headers=hdr)
        return refuse(404, "SUC-1004", "no such endpoint")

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
        if path == "/api/v1/health/ready":
            return httpx.Response(self.ready_status, json={"status": "UP" if self.ready_status == 200 else "DOWN", "node": self.node,
                                                           "schema": "ok", "embedder": self.embedder}, headers=hdr)
        if path == "/api/v1/cluster":
            return httpx.Response(200, json={"epoch": 1, "members": [{"node_id": self.node, "address": str(req.url.copy_with(path=""))}]}, headers=hdr)
        claims = self._claims(req)
        if claims is None:
            return httpx.Response(401, json={"code": "SUC-1001", "detail": "a valid token is required"}, headers=hdr)
        service = "service" in claims["roles"]
        try:
            body = json.loads(req.content or b"{}")
        except ValueError:
            body = {}                                   # an upload: raw bytes

        def refuse(status, code, detail):
            return httpx.Response(status, json={"code": code, "detail": detail}, headers=hdr)

        if path == "/api/v1/console/settings":
            return httpx.Response(200, json=self.console_rows, headers=hdr) if service else refuse(403, "SUC-1003", "service only")
        if path.startswith("/api/v1/auth") and not service:
            return refuse(403, "SUC-1003", "only the console's service identity may do this")
        if path == "/api/v1/auth/demo-people":
            if not self.demo:
                return refuse(404, "SUC-1004", "there is no such page on this installation")
            return httpx.Response(200, json=[{"id": "priya", "name": "Priya", "roles": ["reader"]},
                                             {"id": "elena", "name": "Elena", "roles": ["admin"]}], headers=hdr)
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
            tiles = [TILE, LATER] if "content.read" in u["powers"] else []
            shell = {"user": u, "admin": u["admin"], "menus": menus, "tiles": tiles}
            if self.demo:
                shell.update(demo=True, demoLabel="Demo data")
            return httpx.Response(200, json=shell, headers=hdr)
        if path == "/api/v1/shelves" or path.startswith("/api/v1/shelves/"):
            return self.shelves(req, method, path, claims["sub"], body, refuse, hdr)
        if path == "/api/v1/feed":
            return self.feed(method, dict(req.url.params), claims["sub"], refuse, hdr)
        if path.startswith(("/api/v1/models/", "/api/v1/exams")):
            return self.exams(path, dict(req.url.params), claims["sub"], refuse, hdr)
        if path == "/api/v1/search":
            return self.search(body, claims["sub"], refuse, hdr)
        if path.startswith(("/api/v1/search/models", "/api/v1/search/status", "/api/v1/embed-policies")):
            return self.embedding(req, method, path, claims["sub"], body, refuse, hdr)
        if path == "/api/v1/search/indexing":
            return self.indexing(method, req.url.params, body, claims["sub"], refuse, hdr)
        if path.startswith("/api/v1/access/"):
            return self.access(path.rsplit("/", 1)[1], dict(req.url.params), claims["sub"], refuse, hdr)
        if path.startswith("/api/v1/graph/"):
            return self.graph(req, method, path, claims["sub"], body, refuse, hdr)
        if path == "/api/v1/admin/changes" or path.startswith("/api/v1/admin/changes/"):
            return self.changes(req, method, path, claims["sub"], body, refuse, hdr)
        if path == "/api/v1/holdshelf" or path.startswith("/api/v1/holdshelf/"):
            return self.holdshelf(req, method, path, claims["sub"], body, refuse, hdr)
        if path == "/api/v1/ontologies" or path.startswith(("/api/v1/ontologies/", "/api/v1/stacks/ontologies")):
            return self.ontology(req, method, path, claims["sub"], body, refuse, hdr)
        if path == "/api/v1/reading-rooms" or path.startswith("/api/v1/reading-rooms/"):
            return self.rooms_door(req, method, path, claims["sub"], body, refuse, hdr)
        if path.startswith(("/api/v1/walls", "/api/v1/break-glass", "/api/v1/holds", "/api/v1/retention", "/api/v1/dispositions",
                            "/api/v1/certificates", "/api/v1/dsar", "/api/v1/erasures", "/api/v1/workflows")):
            return governance_door(self, req, method, path[len("/api/v1/"):], claims["sub"], body, refuse, hdr)
        if path.startswith(("/api/v1/tasks", "/api/v1/notices", "/api/v1/ripples/", "/api/v1/volumes/")) or path == "/api/v1/editions/diff" \
                or (path.startswith("/api/v1/editions/") and path.endswith("/affected")):
            return self.ripple(req, method, path, claims["sub"], body, refuse, hdr)
        if path.endswith("/ticks") or (path.startswith("/api/v1/editions/") and path.endswith("/content")):
            return self.time_door(req, path, refuse, hdr)
        if path.startswith(("/api/v1/stacks", "/api/v1/acquisitions", "/api/v1/editions")):
            return self.library(req, method, path, claims["sub"], refuse, hdr)
        if path.startswith("/api/v1/admin/people"):
            return self.people(req, method, path, claims["sub"], body, refuse, hdr)
        if path.startswith("/api/v1/admin/"):
            return self.admin(req, method, path, claims["sub"], body, refuse, hdr)
        return refuse(404, "SUC-1004", "no such endpoint")

    # ------------------------------------------------------------------------------------------------------- diff and ripple (S16)
    diff_state = "DONE"
    ripple_overseer = "root"

    def ripple(self, req, method, path, user, body, refuse, hdr):
        ok = lambda data, status=200: httpx.Response(status, json=data, headers=hdr)
        q = dict(req.url.params)
        if path == "/api/v1/editions/diff":
            self.diff_calls.append(q)
            if q.get("volume") != "cn=Credit Policy,ou=Risk,o=Bank":
                return refuse(404, "SUC-1004", f"There is no volume {q.get('volume')}.")
            if not (q.get("from", "")[:1].isdigit() and q.get("to", "")[:1].isdigit()):
                return refuse(400, "SUC-1000", "from is an Edition number or an instant, such as 2026-03-01T00:00:00Z.")
            if self.diff_state == "PENDING":
                return ok({"state": "PENDING", "jobId": "j1", "sentence": "The comparison is being worked out; ask again shortly."}, 202)
            head = {"volume": q["volume"], "from": 1, "to": 2, "algo": "semantic-diff-1", "state": self.diff_state}
            if self.diff_state == "TOO_LARGE":
                return ok({**head, "sentence": "These Editions are too large to compare: each may have at most 100,000 passages."})
            fact = lambda v: {"tier": 1, "ordinal": 0, "found": True, "kind": "amount", "concept": "https://x/VaRLimit", "subject": None, "op": "=",
                              "value": v, "valueHi": None, "unit": None, "currency": "EUR", "asOf": None}
            quad = lambda o: {"subject": {"value": "https://x/Policy"}, "predicate": {"value": "https://x/owner"}, "object": {"value": o}}
            text = lambda t: {"ordinal": 0, "found": True, "passageKind": "paragraph", "text": t}
            item = lambda i, section, kind, group, a, b, **kw: {"index": i, "section": section, "kind": kind, "group": group, "under": None, "a": a, "b": b, **kw}
            items = [item(0, "NUMBERS", "CHANGED", "document", fact("12000000"), fact("10000000"), difference="-2000000", percent="-16.67"),
                     item(1, "NUMBERS", "ADDED", "reading", None, fact("5")),
                     item(2, "TRIPLES", "CHANGED", "document", quad("<b>Ann</b>"), quad("Bob")),
                     item(3, "TEXT", "CHANGED", "document", text("limit is 12m"), text("limit is <10m>"),
                          marks=[{"op": "=", "text": "limit"}, {"op": "=", "text": "is"}, {"op": "-", "text": "12m"}, {"op": "+", "text": "<10m>"}])]
            return ok({**head, "coarse": True, "ontologiesDiffer": False, "diffSha256": "0" * 64,
                       "counts": {"NUMBERS": {"CHANGED": 1, "ADDED": 1}, "TRIPLES": {"CHANGED": 1}, "TEXT": {"CHANGED": 1}},
                       "items": items, "nextCursor": "4" if not q.get("cursor") else None})
        if path.endswith("/affected"):
            return ok({"items": [{"document": "v-9", "callNumber": "cn=Limits Procedure,ou=Risk,o=Bank", "kind": "ripple.quote"}]
                       if "/c2/" in path else []})
        if path == "/api/v1/notices":
            return ok({"items": [{"answerId": "an-1", "state": self.notice_state, "createdAt": "2027-03-01T00:00:00Z",
                                  "sentence": "An answer you received on 2027-02-01 relied on a passage that has since changed."}]})
        if path.startswith("/api/v1/notices/"):
            self.notice_state = "SEEN"
            return ok({"answerId": "an-1", "state": "SEEN", "changed": True})
        if path.startswith("/api/v1/tasks"):
            if path == "/api/v1/tasks":
                return ok({"items": [t for t in self.tasks_db.values() if t["state"] == q.get("state", "OPEN").upper()]})
            t = self.tasks_db.get(path.split("/")[4])
            if t is None:
                return refuse(404, "SUC-1004", "There is no such task.")
            if method == "POST":
                if t["state"] != "OPEN":
                    return refuse(400, "SUC-1000", "This task is already closed.")
                t.update(state=body["state"], note=body["note"], closedAt="2027-03-02T00:00:00Z")
            return ok(t)
        if path.startswith("/api/v1/ripples/"):
            if user != self.ripple_overseer or not path.endswith("/c2"):
                return refuse(404, "SUC-1004", "There is no such ripple.")
            return ok({"runId": "r1", "card": "c2", "previousCard": "c1", "diffId": "d1", "state": "DONE", "truncated": False, "withheld": 3,
                       "startedAt": "2027-03-01T00:00:00Z", "finishedAt": "2027-03-01T00:00:05Z"})
        if path.startswith("/api/v1/volumes/"):
            if path.split("/")[4] != "v-9":
                return refuse(404, "SUC-1004", "There is no such Volume.")
            if method == "PUT":
                if user != "root":
                    return refuse(403, "SUC-1003", "Naming a Volume's owner needs content.curate there.")
                self.owner = {"owner": "PERSON", "person": body["person"]} if "person" in body else \
                    {"owner": "GROUP", "group": body["group"]} if "group" in body else {"owner": "CURATORS"}
            return ok(self.owner)
        return refuse(404, "SUC-1004", "no such endpoint")

    def _init_ripple(self):
        self.diff_calls: list[dict] = []
        self.notice_state = "NEW"
        self.owner = {"owner": "CURATORS"}
        base = {"document": "v-9", "callNumber": "cn=Limits Procedure,ou=Risk,o=Bank", "shelfId": None, "state": "OPEN",
                "createdAt": "2027-03-01T00:00:00Z", "replacedAt": None, "closedAt": None, "note": None, "shredded": False, "facts": [], "quads": []}
        value = lambda v: {"op": "=", "value": v, "valueHi": None, "date": None, "unit": None, "currency": "EUR", "asOf": None}
        self.tasks_db = {
            "t-1": {**base, "taskId": "t-1", "kind": "ripple.quote", "sentence": "A figure this document quotes has changed in its source.",
                    "source": {"volume": "v-1", "callNumber": "cn=Credit Policy,ou=Risk,o=Bank", "card": "c2", "edition": 2, "previousEdition": 1,
                               "changes": [{"section": "NUMBERS", "ordinal": 0, "kind": "CHANGED", "old": value(12000000), "now": value(1.0e7)}]}},
            "t-2": {**base, "taskId": "t-2", "kind": "ripple.pin", "shelfId": "sh-risk", "sentence": "A pinned Edition has been followed by a newer one.",
                    "source": None}}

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

    # ----------------------------------------------------------------------------------------------------- stacks, dock, editions
    NODES = {"o=Bank": ("LIBRARY", "Bank"), "ou=Risk,o=Bank": ("STACK", "Risk"), "cn=Credit Policy,ou=Risk,o=Bank": ("VOLUME", "Credit Policy")}

    def _node(self, cn, user):
        type_, name = self.NODES[cn]
        root = user == "root"
        m = {"callNumber": cn, "name": name, "type": type_, "children": sum(1 for k in self.NODES if k.endswith("," + cn) and k.count(",") == cn.count(",") + 1),
             "you": {"read": True, "write": root, "curate": root, "manage": root},
             "mayHold": {"LIBRARY": ["WING"], "WING": ["WING", "STACK"], "STACK": ["STACK", "VOLUME"], "VOLUME": []}[type_],
             "protection": {"encryption": "ENVELOPE", "lake": "OBJECT_LOCK", "retainDays": 2555}}
        if type_ == "VOLUME":
            m["editions"] = {"count": 2, "latestVersion": 2, "latestAt": "2027-02-01T00:00:00Z"}
            if root:
                m["maxUploadBytes"] = 16 * 1024 * 1024
        return m

    def library(self, req, method, path, user, refuse, hdr):
        q = dict(req.url.params)
        ok = lambda data, status=200: httpx.Response(status, json=data, headers=hdr)
        if path == "/api/v1/stacks" and method == "GET":
            under = q.get("under")
            if under and under not in self.NODES:
                return refuse(404, "SUC-1004", f"there is no node {under}")
            kids = [k for k in self.NODES if (under is None and k.count(",") == 0) or (under and k.endswith("," + under) and k.count(",") == under.count(",") + 1)]
            return ok({**({"node": self._node(under, user)} if under else {}), "children": [self._node(k, user) for k in kids], "next": None})
        if path == "/api/v1/stacks" and method == "POST":
            body = json.loads(req.content)
            self.made.append({**body, "Idempotency-Key": req.headers.get("Idempotency-Key")})
            if user != "root":
                return refuse(403, "SUC-1003", f"this needs directory.manage over {body['parent']}")
            cn = body["rdn"] + "," + body["parent"]
            return ok({"callNumber": cn, "name": body["name"], "type": body["type"], "children": 0, "you": {}}, 201)
        if path == "/api/v1/editions":
            self.as_of_calls.append(("list", q))
            if self.as_of_busy and ("validAt" in q or "knownAt" in q):
                return refuse(429, "SUC-1029", "Two requests as of a time are already running; try again.")
            return ok([{"cardId": "c1", "version": 1, "committedAt": "2027-01-01T00:00:00Z", "effectiveAt": None, "expiresAt": None,
                        "classification": "INTERNAL", "protection": "ENVELOPE", "graph": f"{self.EX}ed1"},
                       {"cardId": "c2", "version": 2, "committedAt": "2027-02-01T00:00:00Z", "effectiveAt": "2027-03-01T00:00:00Z", "expiresAt": None,
                        "classification": "CONFIDENTIAL", "protection": "ENVELOPE", "graph": f"{self.EX}ed2"}])
        if path == "/api/v1/acquisitions" and method == "POST":
            if user != "root":
                return refuse(403, "SUC-1003", "this needs content.write over " + q.get("volume", ""))
            self.uploads.append({"params": q, "body": req.content, "type": req.headers.get("Content-Type"), "key": req.headers.get("Idempotency-Key")})
            return ok({"cardId": "c3", "edition": q["volume"] + "@3", "acquisition": {"acquisitionId": "acq-3", "state": "RUNNING"}}, 201)
        steps = [{"step": "RECEIVE", "state": "DONE", "node": "suci-1", "doneAt": "2027-03-01T10:00:01Z"},
                 {"step": "EXTRACT", "state": "WAITING"}, {"step": "GRAPH", "state": "PLANNED", "planned": "S8"}]
        acq = {"acquisitionId": "acq-3", "cardId": "c3", "edition": "cn=Credit Policy,ou=Risk,o=Bank@3", "volume": "cn=Credit Policy,ou=Risk,o=Bank",
               "acquiredBy": "root", "state": "RUNNING", "createdAt": "2027-03-01T10:00:00Z", "finishedAt": None, "error": None, "steps": steps}
        if path == "/api/v1/acquisitions":
            return ok([acq] if user == "root" else [])
        if path == "/api/v1/acquisitions/acq-3":
            return ok(acq) if user == "root" else refuse(404, "SUC-1004", "there is no such acquisition")
        return refuse(404, "SUC-1004", "no such endpoint")

    # ------------------------------------------------------------------------------------------------------------------------ people
    def people(self, req, method, path, user, body, refuse, hdr):
        ok = lambda data, status=200: httpx.Response(status, json=data, headers=hdr)
        parts = path.split("/")[5:]                 # after /api/v1/admin/people
        if parts and parts[0] == user and method == "GET" and len(parts) == 1:
            return ok({"id": user, "kind": "USER", "name": PROFILES[user]["displayName"], "library": None, "active": True, "groups": [],
                       "roles": [], "keys": self.keys.get(user, [])})
        if len(parts) >= 2 and parts[1] == "keys" and parts[0] == user:
            pass                                    # one's own keys: no role needed
        elif user != "root":
            return refuse(403, "SUC-1003", "this needs role.assign or audit.read")
        if not parts and method == "GET":
            qs = dict(req.url.params)
            return ok([p for p in self.people_db.values() if (not qs.get("kind") or p["kind"] == qs["kind"]) and qs.get("q", "") in p["id"]])
        if not parts and method == "POST":
            if body["id"] in self.people_db:
                return refuse(409, "SUC-1009", f"there is a principal {body['id']} already")
            self.people_db[body["id"]] = {"id": body["id"], "kind": body["kind"], "name": body["name"], "library": body.get("library"), "active": True,
                                          "lastSignIn": None}
            return ok(self.people_db[body["id"]], 201)
        pid = parts[0]
        if pid not in self.people_db and pid != user:
            return refuse(404, "SUC-1004", f"there is no principal {pid}")
        if len(parts) == 1:
            p = dict(self.people_db[pid])
            p.update(groups=[g for g, ms in self.members.items() if pid in ms], roles=[{"assignmentId": "a-1", "role": "writer", "scope": "ou=Risk,o=Bank",
                     "validFrom": "2027-01-01T00:00:00Z", "grantedBy": "root"}] if pid == "ted" else [])
            if p["kind"] == "GROUP":
                p["members"] = self.members.get(pid, [])
            if p["kind"] == "AGENT":
                p["keys"] = self.keys.get(pid, [])
            return ok(p)
        if parts[1] in ("deactivate", "activate"):
            self.people_db[pid]["active"] = parts[1] == "activate"
            return ok(self.people_db[pid])
        if parts[1] == "members":
            if method == "POST":
                self.members.setdefault(pid, []).append(body["member"])
            else:
                self.members[pid].remove(parts[2])
            return ok({})
        if parts[1] == "keys" and len(parts) == 2:
            k = {"keyId": f"ak_{len(self.keys.get(pid, [])):016x}", "principal": pid, "label": body.get("label") or "key", "createdBy": user,
                 "createdAt": "2027-03-01T00:00:00Z", "expiresAt": "2027-05-30T00:00:00Z", "revokedAt": None, "lastUsedAt": None, "usable": True}
            self.keys.setdefault(pid, []).append(k)
            return ok({**k, "token": "suci_" + k["keyId"] + "_" + "S" * 43, "note": "This is the only time the key is shown."}, 201)
        if parts[1] == "keys" and parts[-1] == "revoke":
            for k in self.keys.get(pid, []):
                if k["keyId"] == parts[2]:
                    k.update(revokedAt="2027-03-02T00:00:00Z", usable=False)
            return ok({})
        return refuse(404, "SUC-1004", "no such endpoint")
