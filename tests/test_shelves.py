# Copyright (c) 2026 Ashutosh Sinha. All rights reserved. Sūci UI. Proprietary: see LICENSE.
"""Shelves: drawn from the server's answers, paged by its cursor, nothing counted; what a person may not see is the "Nothing here" page;
editing forms carry a session-bound token and the shelf's ETag; the server's one-sentence refusals are shown as they are."""
import pytest

from tests.test_admin import csrf_of


def _post(s, path, page="/shelves/new", follow=False, **data):
    return s.post(path, data={"csrf": csrf_of(s.get(page).text), **data}, follow_redirects=follow)


def _sent(server, method):
    return [c for c in server.shelf_calls if c["method"] == method]


def test_the_pages_need_a_sign_in(c):
    for path in ("/shelves", "/shelves/new", "/shelves/add?node=cn=x", "/shelves/sh-risk"):
        r = c.get(path, follow_redirects=False)
        assert r.status_code == 303 and r.headers["location"].startswith("/login?next="), path


def test_the_list_pages_by_cursor_and_is_in_the_menu(server, signed_in):
    s = signed_in("priya")
    assert 'href="/shelves"' in s.get("/home").text
    t = s.get("/shelves").text
    assert "Model Risk" in t and "/shelves/sh-mine" in t and "cursor=page2" in t
    assert "<script>alert(3)</script>" not in t
    t = s.get("/shelves", params={"cursor": "page2", "kind": "SHELF"}).text
    assert "Load more" not in t and server.shelf_calls[-1]["params"] == {"cursor": "page2", "kind": "SHELF"}


def test_a_viewer_sees_members_and_no_editing(server, signed_in):
    s = signed_in("priya")
    t = s.get("/shelves/sh-risk").text
    assert "Credit Policy" in t and "cursor=m2" in t and "Picked by hand" not in t and "Add a member" not in t
    assert "tab=rule" not in t and "tab=sharing" not in t and '"under"' not in t
    assert "Save rule" not in s.get("/shelves/sh-risk?tab=rule").text
    t = s.get("/shelves/sh-risk", params={"cursor": "m2", "validAt": "2027-01-01T10:00"}).text
    assert "Nothing here that you may read." in t and "Load more" not in t
    assert server.shelf_calls[-1]["params"] == {"cursor": "m2", "validAt": "2027-01-01T10:00:00Z"}


@pytest.mark.parametrize("path", ["/shelves/sh-hidden", "/shelves/sh-hidden?tab=rule"])
def test_a_hidden_shelf_is_nothing_here(signed_in, path):
    s = signed_in("priya")
    r = s.get(path)
    assert r.status_code == 404 and "Nothing here" in r.text
    r = _post(s, "/shelves/sh-hidden/members/add", node="cn=x")
    assert r.status_code == 404 and "Nothing here" in r.text


def test_every_form_needs_its_token(server, signed_in):
    s = signed_in("priya")
    for path in ("new", "add", "sh-mine/members/add", "sh-mine/members/remove", "sh-mine/rule", "sh-mine/settings", "sh-mine/shares",
                 "sh-mine/shares/revoke", "sh-mine/proposals", "sh-mine/retire"):
        assert s.post("/shelves/" + path, data={"csrf": "forged"}).status_code == 403, path
    assert not [c for c in server.shelf_calls if c["method"] != "GET"]


def test_making_a_shelf_and_checking_its_rule(server, signed_in):
    s = signed_in("root")
    rule = '{"under":["ou=Risk,o=Bank"]}'
    t = _post(s, "/shelves/new", action="validate", rule=rule).text
    assert "The rule is valid" in t
    t = _post(s, "/shelves/new", action="preview", rule=rule).text
    assert "Preview" in t and "Credit Policy" in t
    r = _post(s, "/shelves/new", action="preview", rule='{"under":["ou=Secret,o=Bank"]}')
    assert r.status_code == 404 and "There is no node ou=Secret,o=Bank." in r.text
    r = _post(s, "/shelves/new", kind="SHELF", name="Risk", home="ou=Risk,o=Bank", mode="DYNAMIC", rule=rule)
    assert r.status_code == 303 and r.headers["location"] == "/shelves/sh-new?done=created"
    assert _sent(server, "POST")[-1]["body"] == {"kind": "SHELF", "home": "ou=Risk,o=Bank", "name": "Risk", "description": None, "mode": "DYNAMIC", "rule": rule}
    _post(s, "/shelves/new", kind="STUDY_TABLE", name="T", days="10")
    assert _sent(server, "POST")[-1]["body"] == {"kind": "STUDY_TABLE", "home": None, "name": "T", "description": None, "days": 10}


def test_add_to_study_table_from_the_stacks(server, signed_in):
    s = signed_in("priya")
    assert "/shelves/add?node=" in s.get("/stacks", params={"under": "ou=Risk,o=Bank"}).text
    t = s.get("/shelves/add", params={"node": server.VOL}).text
    assert "My reading" in t and "Model Risk" not in t
    r = _post(s, "/shelves/add", node=server.VOL, table="sh-mine")
    assert r.headers["location"] == "/shelves/sh-mine?done=added"
    assert _sent(server, "POST")[-1]["body"]["members"] == [{"node": server.VOL, "effect": "INCLUDE", "pinnedEditionNo": None}]
    r = _post(s, "/shelves/add", node=server.VOL, name="Fresh")
    assert r.headers["location"] == "/shelves/sh-new?done=added"


def test_members_rule_sharing_and_retiring(server, signed_in):
    s = signed_in("root")
    page = "/shelves/sh-risk?tab=sharing"
    t = s.get("/shelves/sh-risk").text
    assert "Picked by hand" in t and "tab=rule" in t
    assert _post(s, "/shelves/sh-risk/members/add", page, node=server.VOL, effect="EXCLUDE").status_code == 303
    r = _post(s, "/shelves/sh-risk/members/add", page, node="ou=Secret,o=Bank")
    assert r.status_code == 404 and "There is no node ou=Secret,o=Bank." in r.text and "Model Risk" in r.text
    assert _post(s, "/shelves/sh-risk/members/remove", page, node=server.VOL, effect="EXCLUDE").status_code == 303
    assert _sent(server, "DELETE")[-1]["params"] == {"node": server.VOL, "effect": "EXCLUDE"}
    assert "&#34;under&#34;" in s.get("/shelves/sh-risk?tab=rule").text
    r = _post(s, "/shelves/sh-risk/rule", page, mode="DYNAMIC", rule="{}", etag='"e1"')
    assert r.headers["location"] == "/shelves/sh-risk?done=saved&tab=rule" and _sent(server, "PATCH")[-1]["ifMatch"] == '"e1"'
    r = _post(s, "/shelves/sh-risk/rule", page, mode="DYNAMIC", rule="typed text", etag='"old"')
    assert r.status_code == 409 and "The shelf changed since it was read." in r.text and "typed text" in r.text
    assert _post(s, "/shelves/sh-risk/settings", page, name="N", etag='"e1"').status_code == 303
    r = _post(s, "/shelves/sh-risk/shares", page, principal="ted", role="VIEW")
    assert "done=shared" in r.headers["location"]
    r = _post(s, "/shelves/sh-risk/shares", page, principal="risk-team", role="EDIT")
    assert "done=proposed" in r.headers["location"] and "Sent for approval" in s.get(r.headers["location"]).text
    assert "done=revoked" in _post(s, "/shelves/sh-risk/shares/revoke", page, principal="ted").headers["location"]
    r = _post(s, "/shelves/sh-risk/proposals", page, action="rehome", home="o=Bank")
    assert "done=proposed" in r.headers["location"]
    assert _post(s, "/shelves/sh-risk/retire", page).status_code == 400
    assert _post(s, "/shelves/sh-risk/retire", page, confirm="yes").headers["location"] == "/shelves?done=retired"


def test_the_graph_tab_narrows_the_query_to_the_shelf(server, signed_in):
    s = signed_in("priya")
    assert "/graph?shelf=sh-risk" in s.get("/shelves/sh-risk?tab=graph").text
    assert 'name="shelf" value="sh-risk"' in s.get("/graph?shelf=sh-risk").text


@pytest.mark.parametrize("kind,after,words", [("shelf.share", {"shelf": "Model Risk", "principal": "risk-team", "role": "EDIT"}, "Share with"),
                                              ("shelf.publish", {"shelf": "My reading", "home": "ou=Risk,o=Bank"}, "New home")])
def test_shelf_changes_in_approvals(server, signed_in, kind, after, words):
    server.changes_db["chg-s"] = {**server.changes_db["c-1"], "changeId": "chg-s", "kind": kind, "diff": {"before": {"shelf": after["shelf"]}, "after": after}}
    t = signed_in("root").get("/admin/approvals/change", params={"id": "chg-s"}).text
    assert "Shelf change" in t and words in t and "Approve" in t
