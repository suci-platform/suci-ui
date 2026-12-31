# Copyright (c) 2026 Ashutosh Sinha. All rights reserved. Sūci UI. Proprietary: see LICENSE.
"""Sūci Server's governance doors (S17 §9), canned, in the shapes of its controllers. `root` holds every right; anyone else gets the 404 of a missing thing, except their own grants, crossings and notices."""
import json
import re

import httpx

NO = "There is no such thing."
CHANGE = {"changeId": "ch-1", "state": "PROPOSED"}
GRANT = {"grantId": "g-1", "person": "ted", "node": "ou=Risk,o=Bank", "mode": "APPROVED", "openedAt": "2027-03-01T09:00:00Z",
         "expiresAt": "2027-03-01T13:00:00Z", "ends": "2027-03-01T13:00:00Z", "closedBy": None, "reviewedBy": None, "outcome": None}
CROSSING = {"crossingId": "x-1", "wallId": "w-1", "person": "ted", "validFrom": "2027-03-01T09:00:00Z", "expiresAt": "2027-03-08T09:00:00Z",
            "ends": "2027-03-08T09:00:00Z", "endedBy": None, "reviewedBy": None, "outcome": None}
WALL = {"wallId": "w-1", "code": "DEAL-7", "state": "OPEN", "nodes": ["ou=Market Risk,o=Bank"], "createdBy": "root",
        "createdAt": "2027-03-01T09:00:00Z"}
MATTER = {"matterId": "m-1", "code": "LIT-9", "state": "OPEN", "openedBy": "root", "openedAt": "2027-03-01T09:00:00Z", "releasedAt": None,
          "scopes": [{"kind": "NODE", "node": "ou=Risk,o=Bank"}]}
ITEM = {"itemId": "i-1", "cardId": "c1", "scheduleId": "s-1", "scheduleVersion": 1, "dueOn": "2027-03-01", "state": "APPROVED",
        "decision": "DESTROY", "keepUntil": None, "decidedBy": "ann", "approvedBy": "bob", "destroyedBy": None, "certificateId": None}
CERT = {"certificateId": "cert-1", "cardId": "c1", "callNumber": "cn=Old Policy,o=Bank", "edition": 1, "keyId": "k-1",
        "keyWipedAt": "2027-03-02T00:00:00Z", "basis": "RETENTION", "detail": "R-7", "decidedBy": "ann", "approvedBy": "bob",
        "destroyedBy": "cat", "removed": {"passages": 4}, "at": "2027-03-02T00:00:00Z", "body": "{\"card\":\"c1\"}", "signature": "c2ln",
        "signingKeyId": "sk-1", "mlDsaPublic": "bWw=", "ed25519Public": "ZWQ=", "verified": True}
CASE = {"caseId": "case-1", "state": "SEARCHED", "openedBy": "root", "proposedAt": "2027-03-01T09:00:00Z",
        "openedAt": "2027-03-01T10:00:00Z", "expiresAt": "2027-03-31T10:00:00Z", "closedAt": None}


def _hit(n, card, readable, review="PENDING"):
    return {"hitId": f"h-{n}", "cardId": card, "callNumber": f"cn=Doc {n},o=Bank", "edition": n, "kind": "PASSAGE", "tier": 1,
            "ordinal": n, "quad": None, "answerId": None, "auditId": None, "review": review, "readable": readable,
            "read": f"/api/v1/editions/{card}/content" if readable else None}


HITS = [_hit(1, "c1", True), _hit(2, "c2", True, "INCLUDED"), _hit(3, "c3", False)]
ERASURE = {"erasureId": "e-1", "basis": "DSAR", "caseId": "case-1", "state": "APPROVED", "proposedBy": "ann", "approvedBy": "bob",
           "cards": ["c2"], "editions": [{"cardId": "c2", "callNumber": "cn=Doc 2,o=Bank", "edition": 2, "state": "APPROVED",
                                          "destroyedBy": None, "certificateId": None, "failure": None}]}
SCHEDULE = {"scheduleId": "s-1", "version": 1, "code": "R-7", "recordClass": None, "period": "P7Y", "trigger": "SUPERSEDED",
            "eventConcept": None, "action": "REVIEW", "citation": "Act s.4"}
RUN = {"runId": "r-1", "cardId": "c1", "definitionId": "d-1", "author": "ted", "step": 1, "state": "OPEN", "reason": None}
DEFINITION = {"definitionId": "d-1", "code": "review-approve", "version": 1, "steps": [{"permission": "content.write", "people": 1}]}


def governance_door(server, req, method, path, user, body, refuse, hdr):
    if not hasattr(server, "gov_posts"):
        server.gov_posts, server.gov_fail = [], {}
    ok = lambda data: httpx.Response(200, json=data, headers=hdr)
    q = dict(req.url.params)
    if method == "POST":
        server.gov_posts.append((path, json.loads(req.content or b"null")))
    if (method, path) in server.gov_fail:
        status, detail = server.gov_fail[(method, path)]
        return refuse(status, "SUC-1000", detail)
    officer = user == "root"
    # everyone's own
    if path in ("break-glass/mine", "walls/crossings/mine"):
        own = GRANT if path.startswith("break") else CROSSING
        return ok({"items": [own] if user in server.elevated else []})
    if path == "holds/notices":
        return ok({"items": [{"matterId": "m-1", "code": "LIT-9", "instruction": "Keep everything this matter holds until it is released."}]})
    if path == "holds/m-1/acknowledge":
        return ok({"matterId": "m-1", "acknowledged": True})
    if not officer:
        return refuse(404, "SUC-1004", NO)
    if method == "GET":
        table = {
            "walls": {"items": [WALL]}, "walls/w-1": WALL, "walls/w-1/insiders": {"items": [{"person": "ann"}, {"group": "rates"}]},
            "walls/crossings/unreviewed": {"items": [CROSSING]}, "walls/crossings/x-1/reason": {"reason": "Deal cover"},
            "break-glass/unreviewed": {"items": [GRANT]}, "break-glass/g-1/reads": {"items": ["cn=Limits,ou=Risk,o=Bank"]},
            "break-glass/g-1/reason": {"reason": "Night incident"},
            "holds": {"items": [MATTER]}, "holds/m-1": MATTER, "holds/m-1/title": {"title": "Smith v Bank"},
            "holds/m-1/custodians": {"items": [{"person": "ted", "notifiedAt": "2027-03-01T09:00:00Z", "acknowledgedAt": None}]},
            "retention/schedules": {"items": [SCHEDULE]},
            "retention/bindings": {"items": [{"node": "o=Bank", "scheduleId": "s-1", "setBy": "ann", "since": "2027-01-01T00:00:00Z"}]},
            "dispositions": {"items": [ITEM]}, "dispositions/i-1": ITEM, "certificates/cert-1": CERT,
            "dsar/cases": {"cases": [CASE]}, "dsar/cases/case-1": CASE, "dsar/cases/case-1/hits": {"hits": HITS},
            "dsar/tasks/t-9": {"taskId": "t-9", "caseId": "case-1", "cardId": "c3", "callNumber": "cn=Doc 3,o=Bank", "edition": 3,
                               "identifiers": ["Jane Roe"], "hits": [HITS[2]]},
            "erasures": {"erasures": [ERASURE]}, "erasures/e-1": ERASURE, "workflows": {"items": [DEFINITION]},
            "workflows/runs/r-1": RUN, "workflows/runs": {"items": [RUN]},
        }
        if path == "retention/events":
            return ok({"items": [{"eventId": "ev-1", "volume": q["volume"], "concept": "closed", "occurredOn": "2027-02-02",
                                  "recordedBy": "ann"}]}) if q.get("volume") == "cn=Loans,o=Bank" else refuse(404, "SUC-1004", NO)
        if path == "workflows/bindings":
            return ok({"node": q["node"], "definition": DEFINITION}) if q.get("node") == "o=Bank" else refuse(404, "SUC-1004", "There is no such node.")
        return ok(table[path]) if path in table else refuse(404, "SUC-1004", NO)
    if path == "walls":
        return ok(WALL)
    if path == "holds":
        return ok(MATTER)
    if path == "erasures":
        return ok(ERASURE)
    if path == "dsar/cases":
        return ok({"caseId": "case-1", **CHANGE})
    if re.search(r"/(close|review|end|acknowledge|remove|decide|destroy|scopes|nodes)$", path) and not path.startswith("walls/w-1/close") \
            and path != "walls/w-1/nodes/remove":
        return ok({"done": True})
    return ok(CHANGE)
