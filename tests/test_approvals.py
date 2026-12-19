# Copyright (c) 2026 Ashutosh Sinha. All rights reserved. Sūci UI. Proprietary: see LICENSE.
"""Approvals: Waiting and Mine tabs, the diff as escaped text, actions only where the server's `you` flags allow, confirm pages first, and
the server's one-sentence refusals shown as they are."""
from tests.test_admin import csrf_of

C1 = {"id": "c-1"}


def test_approvals_need_a_sign_in(c):
    for path in ("/admin/approvals", "/admin/approvals/change?id=c-1"):
        r = c.get(path, follow_redirects=False)
        assert r.status_code == 303 and r.headers["location"].startswith("/login?next=")


def test_waiting_and_mine_tabs(signed_in):
    s = signed_in("root")
    t = s.get("/admin/approvals").text
    assert "Grant reader to nina" in t and "Set retention" in t and "role.assign" in t
    t = s.get("/admin/approvals", params={"tab": "mine"}).text
    assert "Set retention" in t and "Grant reader to nina" not in t


def test_the_diff_is_escaped(signed_in):
    t = signed_in("root").get("/admin/approvals/change", params=C1).text
    assert "<script>alert(2)</script>" not in t and "&lt;script&gt;alert(2)&lt;/script&gt;" in t
    assert "nina" in t and "ou=Risk,o=Bank" in t and "2027-03-08 00:00" in t and "2027-03-01 08:00" in t and "role.assign" in t


def test_buttons_follow_the_servers_flags(server, signed_in):
    s = signed_in("root")
    t = s.get("/admin/approvals/change", params=C1).text
    assert ">Approve<" in t and ">Reject<" in t and ">Withdraw<" not in t
    t = s.get("/admin/approvals/change", params={"id": "c-2"}).text
    assert ">Withdraw<" in t and ">Approve<" not in t and ">Reject<" not in t
    server.change_flags = {"approve": False, "reject": False, "withdraw": False}
    t = s.get("/admin/approvals/change", params=C1).text
    assert ">Approve<" not in t and ">Reject<" not in t and ">Withdraw<" not in t and "cannot act" in t


def test_approve_confirms_first_then_applies(server, signed_in):
    s = signed_in("root")
    token = csrf_of(s.get("/admin/approvals/change", params=C1).text)
    r = s.post("/admin/approvals/confirm", data={"id": "c-1", "action": "approve", "text": "seen the ticket", "csrf": token})
    assert r.status_code == 200 and "Approve: confirm" in r.text and "seen the ticket" in r.text and not server.change_calls
    done = s.post("/admin/approvals/act", data={"id": "c-1", "action": "approve", "text": "seen the ticket", "csrf": csrf_of(r.text)}, follow_redirects=False)
    assert done.status_code == 303 and "done=approved" in done.headers["location"]
    assert server.change_calls == [{"id": "c-1", "action": "approve", "body": {"note": "seen the ticket"}}]
    t = s.get(done.headers["location"]).text
    assert "Approved and applied." in t and "APPLIED" in t and ">Approve<" not in t


def test_reject_needs_a_reason_of_ten_characters(server, signed_in):
    s = signed_in("root")
    token = csrf_of(s.get("/admin/approvals/change", params=C1).text)
    for step in ("confirm", "act"):
        r = s.post(f"/admin/approvals/{step}", data={"id": "c-1", "action": "reject", "text": "no", "csrf": token})
        assert r.status_code == 400 and "at least 10 characters" in r.text
    assert not server.change_calls
    r = s.post("/admin/approvals/confirm", data={"id": "c-1", "action": "reject", "text": "not needed for this role", "csrf": token})
    assert "Reject: confirm" in r.text
    s.post("/admin/approvals/act", data={"id": "c-1", "action": "reject", "text": "not needed for this role", "csrf": token})
    assert server.change_calls == [{"id": "c-1", "action": "reject", "body": {"reason": "not needed for this role"}}]
    assert server.changes_db["c-1"]["state"] == "REJECTED"


def test_withdraw_goes_through_confirm(server, signed_in):
    s = signed_in("root")
    token = csrf_of(s.get("/admin/approvals/change", params={"id": "c-2"}).text)
    r = s.post("/admin/approvals/confirm", data={"id": "c-2", "action": "withdraw", "csrf": token})
    assert "Withdraw: confirm" in r.text and not server.change_calls
    done = s.post("/admin/approvals/act", data={"id": "c-2", "action": "withdraw", "csrf": token}, follow_redirects=False)
    assert "done=withdrawn" in done.headers["location"] and server.changes_db["c-2"]["state"] == "WITHDRAWN"
    assert server.change_calls[0]["body"] == {}


def test_stale_is_shown_as_the_servers_sentence(server, signed_in):
    server.stale = True
    s = signed_in("root")
    token = csrf_of(s.get("/admin/approvals/change", params=C1).text)
    r = s.post("/admin/approvals/act", data={"id": "c-1", "action": "approve", "csrf": token})
    assert r.status_code == 409 and "STALE: the access changed since this was proposed; propose it again" in r.text


def test_another_refusal_is_shown_as_it_is(server, signed_in):
    s = signed_in("root")
    token = csrf_of(s.get("/admin/approvals/change", params={"id": "c-2"}).text)
    r = s.post("/admin/approvals/act", data={"id": "c-2", "action": "approve", "csrf": token})
    assert r.status_code == 403 and "you may not approve this change" in r.text


def test_a_forged_form_is_refused(server, signed_in):
    s = signed_in("root")
    for step in ("confirm", "act"):
        r = s.post(f"/admin/approvals/{step}", data={"id": "c-1", "action": "approve", "csrf": "forged"})
        assert r.status_code == 403 and "expired" in r.text
    assert not server.change_calls


def test_a_person_who_may_not_see_approvals_gets_the_servers_refusal(signed_in):
    r = signed_in("priya").get("/admin/approvals")
    assert r.status_code == 403 and "this needs change.approve" in r.text


def test_reason_failure_and_nulls_are_shown(server, signed_in):
    server.changes_db["c-1"].update(reason="to read the Risk policies", failure="the role no longer exists", subject=None, scope=None)
    t = signed_in("root").get("/admin/approvals/change", params={"id": "c-1"}).text
    assert "to read the Risk policies" in t and "the role no longer exists" in t and "None" not in t and "—" in t
