# Copyright (c) 2026 Ashutosh Sinha. All rights reserved. Sūci UI. Proprietary: see LICENSE.
"""The S17 governance screens: the console draws what the server returns and posts forms; a 404 is "Nothing here", a refusal is the
server's one sentence, and sealed words are only sent or shown when the server returns them."""
import pytest

from tests.test_admin import csrf_of

PAGES = {
    "/governance/walls": "DEAL-7", "/governance/walls/w-1": "rates", "/governance/walls/crossings": "Propose a crossing",
    "/governance/break-glass": "Ask for break-glass", "/governance/break-glass/g-1": "cn=Limits,ou=Risk,o=Bank",
    "/governance/holds": "LIT-9", "/governance/holds/m-1": "Custodians", "/governance/holds/notices": "Acknowledge",
    "/governance/retention": "P7Y", "/governance/retention?volume=cn=Loans,o=Bank": "2027-02-02",
    "/governance/disposition": "2027-03-01", "/governance/disposition/i-1": "cannot be undone",
    "/governance/certificates/cert-1": "verified by the server", "/governance/privacy": "case-1",
    "/governance/privacy/cases/case-1": "not in your scope", "/governance/privacy/tasks/t-9": "Jane Roe",
    "/governance/privacy/erasures/e-1": "cn=Doc 2,o=Bank", "/governance/workflows": "review-approve",
    "/governance/workflows/runs/r-1": "Approve this step",
}
OWN = ("/governance/walls/crossings", "/governance/break-glass", "/governance/holds/notices")       # anyone may open these


@pytest.mark.parametrize("path, words", PAGES.items())
def test_a_screen_draws_what_the_server_returns(signed_in, path, words):
    r = signed_in("root").get(path)
    assert r.status_code == 200 and words in r.text, r.text


@pytest.mark.parametrize("path", [p for p in PAGES if p not in OWN])
def test_without_the_right_a_screen_is_nothing_here(signed_in, path):
    r = signed_in("priya").get(path)
    assert r.status_code == 404 and "Nothing here" in r.text and "role you do not hold" not in r.text


@pytest.mark.parametrize("path", PAGES)
def test_the_screens_need_a_sign_in(c, path):
    r = c.get(path, follow_redirects=False)
    assert r.status_code == 303 and r.headers["location"].startswith("/login?next=")


def test_a_reader_sees_only_their_own_part(signed_in):
    s = signed_in("priya")
    for path in ("/governance/walls/crossings", "/governance/break-glass"):
        t = s.get(path).text
        assert "Unreviewed" not in t and "Ask" in t


def post(s, page, path, data):
    token = csrf_of(s.get(page).text)
    return s.post(path, data={**data, "csrf": token}, follow_redirects=False)


POSTS = [
    ("/governance/walls", "/governance/walls", {"code": "D", "nodes": "ou=A,o=Bank\nou=B,o=Bank", "reason": "deal"},
     "walls", {"code": "D", "nodes": ["ou=A,o=Bank", "ou=B,o=Bank"], "reason": "deal"}),
    ("/governance/walls/w-1", "/governance/walls/w-1/nodes", {"node": "ou=C,o=Bank"}, "walls/w-1/nodes", {"node": "ou=C,o=Bank"}),
    ("/governance/walls/w-1", "/governance/walls/w-1/nodes/remove", {"node": "ou=C,o=Bank", "reason": "x"},
     "walls/w-1/nodes/remove", {"node": "ou=C,o=Bank", "reason": "x"}),
    ("/governance/walls/w-1", "/governance/walls/w-1/insiders/first", {"persons": "a\nb", "groups": "", "reason": "x"},
     "walls/w-1/insiders/first", {"persons": ["a", "b"], "groups": [], "reason": "x"}),
    ("/governance/walls/w-1", "/governance/walls/w-1/insiders", {"kind": "group", "name": "rates", "reason": "x"},
     "walls/w-1/insiders", {"group": "rates", "reason": "x"}),
    ("/governance/walls/w-1", "/governance/walls/w-1/insiders/remove", {"kind": "person", "name": "ann"},
     "walls/w-1/insiders/remove", {"person": "ann"}),
    ("/governance/walls/w-1", "/governance/walls/w-1/close", {"reason": "over"}, "walls/w-1/close", {"reason": "over"}),
    ("/governance/walls/crossings", "/governance/walls/crossings",
     {"wall": "w-1", "person": "ted", "length": "3", "unit": "days", "reason": "cover"},
     "walls/w-1/crossings", {"person": "ted", "days": 3, "reason": "cover"}),
    ("/governance/walls/crossings", "/governance/walls/crossings/x-1/end", {}, "walls/crossings/x-1/end", None),
    ("/governance/walls/crossings", "/governance/walls/crossings/x-1/review", {"outcome": "JUSTIFIED", "note": "ok"},
     "walls/crossings/x-1/review", {"outcome": "JUSTIFIED", "note": "ok"}),
    ("/governance/break-glass", "/governance/break-glass", {"node": "ou=Risk,o=Bank", "reason": "night", "mode": "APPROVED"},
     "break-glass", {"node": "ou=Risk,o=Bank", "reason": "night", "mode": "APPROVED"}),
    ("/governance/break-glass", "/governance/break-glass/g-1/close", {}, "break-glass/g-1/close", None),
    ("/governance/break-glass/g-1", "/governance/break-glass/g-1/review", {"outcome": "NOT_JUSTIFIED", "note": "no"},
     "break-glass/g-1/review", {"outcome": "NOT_JUSTIFIED", "note": "no"}),
    ("/governance/holds", "/governance/holds", {"code": "L", "title": "T", "kind": "CARD", "value": "c1", "custodians": "ted"},
     "holds", {"code": "L", "title": "T", "custodians": ["ted"], "scopes": [{"kind": "CARD", "card": "c1"}]}),
    ("/governance/holds/m-1", "/governance/holds/m-1/scopes", {"kind": "CUSTODIAN", "value": "ted"},
     "holds/m-1/scopes", {"kind": "CUSTODIAN", "person": "ted"}),
    ("/governance/holds/m-1", "/governance/holds/m-1/release", {"reason": "settled"}, "holds/m-1/release", {"reason": "settled"}),
    ("/governance/holds/notices", "/governance/holds/m-1/acknowledge", {}, "holds/m-1/acknowledge", None),
    ("/governance/retention", "/governance/retention/schedules",
     {"code": "R", "period": "P7Y", "trigger": "PUBLISHED", "action": "REVIEW", "citation": "Act", "reason": "law"},
     "retention/schedules", {"code": "R", "period": "P7Y", "trigger": "PUBLISHED", "action": "REVIEW", "citation": "Act", "reason": "law"}),
    ("/governance/retention", "/governance/retention/bindings", {"node": "o=Bank", "schedule": "s-1", "reason": "x"},
     "retention/bindings", {"node": "o=Bank", "schedule": "s-1", "reason": "x"}),
    ("/governance/retention", "/governance/retention/events", {"volume": "cn=Loans,o=Bank", "concept": "closed", "occurred_on": "2027-02-02"},
     "retention/events", {"volume": "cn=Loans,o=Bank", "concept": "closed", "occurredOn": "2027-02-02"}),
    ("/governance/disposition/i-1", "/governance/disposition/i-1/decide", {"decision": "KEEP", "keep_until": "2030-01-01", "reason": "x"},
     "dispositions/i-1/decide", {"decision": "KEEP", "keepUntil": "2030-01-01", "reason": "x"}),
    ("/governance/disposition/i-1", "/governance/disposition/i-1/approve", {"reason": "due"}, "dispositions/i-1/approve", {"reason": "due"}),
    ("/governance/disposition/i-1", "/governance/disposition/i-1/destroy", {"sure": "yes"}, "dispositions/i-1/destroy", None),
    ("/governance/privacy", "/governance/privacy/cases", {"names": "Jane Roe\nJ. Roe", "reason": "request"},
     "dsar/cases", {"names": ["Jane Roe", "J. Roe"], "reason": "request"}),
    ("/governance/privacy/cases/case-1", "/governance/privacy/cases/case-1/close", {}, "dsar/cases/case-1/close", None),
    ("/governance/privacy/cases/case-1", "/governance/privacy/cases/case-1/hits/h-1/review", {"review": "EXCLUDED"},
     "dsar/cases/case-1/hits/h-1/review", {"review": "EXCLUDED"}),
    ("/governance/privacy/cases/case-1", "/governance/privacy/erasures", {"basis": "DSAR", "case": "case-1", "card": "c2", "reason": "art 17"},
     "erasures", {"basis": "DSAR", "caseId": "case-1", "reason": "art 17", "cards": ["c2"]}),
    ("/governance/privacy/erasures/e-1", "/governance/privacy/erasures/e-1/editions/c2/destroy", {"sure": "yes"},
     "erasures/e-1/editions/c2/destroy", None),
    ("/governance/workflows", "/governance/workflows", {"code": "two", "steps": "content.write 2\nchange.approve"},
     "workflows", {"code": "two", "steps": [{"permission": "content.write", "people": 2}, {"permission": "change.approve", "people": 1}]}),
    ("/governance/workflows", "/governance/workflows/bindings", {"node": "o=Bank", "definition": "d-1", "reason": "x"},
     "workflows/bindings", {"node": "o=Bank", "definition": "d-1", "reason": "x"}),
    ("/governance/workflows/runs/r-1", "/governance/workflows/runs/r-1/approve", {}, "workflows/runs/r-1/approve", None),
    ("/governance/workflows/runs/r-1", "/governance/workflows/runs/r-1/reject", {"reason": "No."},
     "workflows/runs/r-1/reject", {"reason": "No."}),
]


@pytest.mark.parametrize("page, path, form, door, body", POSTS, ids=[p[1] for p in POSTS])
def test_a_form_posts_what_the_server_takes(server, signed_in, page, path, form, door, body):
    s = signed_in("root")
    r = post(s, page, path, form)
    assert r.status_code == 303, r.text
    assert server.gov_posts == [(door, body)]
    assert s.get(r.headers["location"]).status_code == 200


def test_a_proposal_says_so_and_links_the_change(signed_in):
    s = signed_in("root")
    r = post(s, "/governance/walls/w-1", "/governance/walls/w-1/close", {"reason": "over"})
    t = s.get(r.headers["location"]).text
    assert "a second person approves it" in t and "/admin/approvals/change?id=ch-1" in t


def test_a_bad_token_sends_nothing(server, signed_in):
    r = signed_in("root").post("/governance/walls", data={"code": "D", "csrf": "no"})
    assert r.status_code == 403 and "expired" in r.text and not getattr(server, "gov_posts", [])


def test_a_refusal_is_the_servers_sentence_and_the_sealed_words_are_not_drawn_back(server, signed_in):
    s = signed_in("root")
    s.get("/governance/break-glass")
    server.gov_fail = {("POST", "break-glass"): (409, "Emergency break-glass is off.")}
    s.get("/governance/break-glass")
    token = csrf_of(s.get("/governance/break-glass").text)
    r = s.post("/governance/break-glass", data={"node": "o=Bank", "reason": "SECRET-REASON", "mode": "EMERGENCY", "csrf": token})
    assert r.status_code == 409 and "Emergency break-glass is off." in r.text and "SECRET-REASON" not in r.text


def test_a_reason_is_shown_only_where_the_server_returns_it(signed_in):
    s = signed_in("root")
    assert "Night incident" not in s.get("/governance/break-glass/g-1").text
    assert "Night incident" in s.get("/governance/break-glass/g-1/reason").text
    assert "Deal cover" in s.get("/governance/walls/crossings/x-1/reason").text
    assert "Smith v Bank" not in s.get("/governance/holds/m-1").text
    assert "Smith v Bank" in s.get("/governance/holds/m-1?title=1").text
    assert signed_in("priya").get("/governance/break-glass/g-1/reason").status_code == 404


def test_a_destruction_wants_the_box_ticked(server, signed_in):
    s = signed_in("root")
    for page in ("/governance/disposition/i-1", "/governance/privacy/erasures/e-1"):
        path = page + ("/destroy" if "disposition" in page else "/editions/c2/destroy")
        r = post(s, page, path, {})
        assert r.status_code == 400 and "Tick the box" in r.text
    assert not getattr(server, "gov_posts", [])


def test_the_certificate_downloads_as_the_servers_json(signed_in):
    r = signed_in("root").get("/governance/certificates/cert-1?download=1")
    assert r.json()["signature"] == "c2ln" and "attachment" in r.headers["content-disposition"]


def test_a_review_task_reviews_its_own_document(server, signed_in):
    s = signed_in("root")
    t = s.get("/governance/privacy/tasks/t-9").text
    assert 'name="task" value="t-9"' in t
    r = post(s, "/governance/privacy/tasks/t-9", "/governance/privacy/cases/case-1/hits/h-3/review", {"review": "INCLUDED", "task": "t-9"})
    assert r.headers["location"] == "/governance/privacy/tasks/t-9?done=1"
    server.gov_fail = {("GET", "dsar/tasks/t-9"): (404, "There is no such task.")}
    r = s.get(r.headers["location"], follow_redirects=False)
    assert r.status_code == 303 and r.headers["location"] == "/tasks"


def test_the_banner_is_there_only_under_break_glass_or_a_crossing(server, signed_in):
    s = signed_in("priya")
    assert "You are reading under" not in s.get("/tasks").text
    server.elevated = ("priya",)
    t = s.get("/tasks").text
    assert "under break-glass at" in t and "2027-03-01 13:00" in t and "under a wall crossing" in t and "2027-03-08 09:00" in t


def test_tasks_of_the_new_kinds_lead_to_their_screens(server, signed_in):
    base = dict(server.tasks_db["t-1"], source=None, note=None, mayClose=False)
    for kind, extra in (("dsar.review", {}), ("review.step", {"runId": "r-1"}), ("hold.notice", {"callNumber": None})):
        server.tasks_db["t-" + kind] = {**base, "taskId": "t-" + kind, "kind": kind, **extra}
    s = signed_in("priya")
    t = s.get("/tasks").text
    assert "/governance/privacy/tasks/t-dsar.review" in t and "/governance/workflows/runs/r-1" in t and "/governance/holds/notices" in t
    t = s.get("/tasks/t-hold.notice").text
    assert "Do this task" in t and "Close this task" not in t


def test_the_workflows_page_lists_runs_and_what_applies_at_a_node(signed_in):
    s = signed_in("root")
    assert "/governance/workflows/runs/r-1" in s.get("/governance/workflows").text
    assert "<b>review-approve</b>" in s.get("/governance/workflows", params={"node": "o=Bank"}).text
    r = s.get("/governance/workflows", params={"node": "o=Nowhere"})
    assert r.status_code == 404 and "There is no such node." in r.text


def test_a_review_hold_leads_to_its_run(server, signed_in):
    server.holds_db["h-rev"] = server.make_hold("h-rev", "cn=Credit Policy,ou=Risk,o=Bank;3", "ted")
    s = signed_in("root")
    assert "/governance/workflows/runs/" not in s.get("/holdshelf/hold", params={"id": "h-rev"}).text
    server.holds_db["h-rev"]["runId"] = "r-1"
    assert "/governance/workflows/runs/r-1" in s.get("/holdshelf/hold", params={"id": "h-rev"}).text
