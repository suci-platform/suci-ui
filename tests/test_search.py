# Copyright (c) 2026 Ashutosh Sinha. All rights reserved. Sūci UI. Proprietary: see LICENSE.
"""Search: grouped by Edition, snippets marked safely, the server's sentences shown as they are, and the Access explorer's questions and
search-at-a-node switch."""
from app.routes.search_routes import marked
from tests.test_admin import csrf_of


def find(s, query="credit", **kw):
    token = csrf_of(s.get("/search").text)
    return s.post("/search", data={"query": query, "csrf": token, **kw})


def test_search_pages_need_a_sign_in(c):
    for path in ("/search", "/admin/access"):
        r = c.get(path, follow_redirects=False)
        assert r.status_code == 303 and r.headers["location"].startswith("/login?next=")


def test_results_are_grouped_by_edition_in_order(signed_in):
    t = find(signed_in("priya")).text
    assert t.index("ou=Risk,o=Bank@1") < t.index("ou=Risk,o=Bank/b@3")
    assert t.count("ou=Risk,o=Bank@1") == 1 and "Other policy" in t and 'href="/stacks?under=cn%3DPolicy%2Cou%3DRisk%2Co%3DBank"' in t
    assert "<mark>credit</mark> limits apply" in t and "Word match: no. 2" in t and "Meaning match: no. 5" in t
    assert "More may match" not in t


def test_hostile_text_is_escaped_in_snippet_heading_and_title(signed_in):
    t = find(signed_in("priya")).text
    for raw in ("<script>alert(1)</script>", "<img src=x onerror=alert(1)>", "<b>Credit</b>"):
        assert raw not in t
    assert "&lt;script&gt;alert(1)&lt;/script&gt;" in t and "&lt;img src=x onerror=alert(1)&gt;" in t and "&lt;b&gt;Credit&lt;/b&gt; policy" in t
    assert "<mark>credit</mark>" in t                      # offsets count UTF-16 units: the emoji before the word is two


def test_marking_skips_offsets_that_do_not_fit():
    assert marked("abc", [[0, 1], [5, 9], [1, 2], [0, 3], "x"]) == [("a", True), ("b", True), ("c", False)]
    assert marked("<b>x", None) == [("<b>x", False)] and marked("", [[0, 1]]) == []


def test_truncated_says_to_refine(signed_in):
    assert "More may match: refine your search." in find(signed_in("priya"), "credit MANY").text


def test_an_empty_result_says_only_that_nothing_matches(signed_in):
    t = find(signed_in("priya"), "NOTHING").text
    assert "Nothing you may read matches." in t and "More may match" not in t


def test_the_form_sends_what_was_chosen(server, signed_in):
    find(signed_in("priya"), under="o=Bank", validAt="2027-01-01T00:00:00Z")
    assert server.search_calls[-1] == {"query": "credit", "under": "o=Bank", "validAt": "2027-01-01T00:00:00Z"}


def test_errors_are_the_servers_sentences(signed_in):
    s = signed_in("priya")
    r = find(s, under="cn=Nope,o=Bank")
    assert r.status_code == 404 and "there is no node cn=Nope,o=Bank" in r.text
    r = find(s, "BUSY")
    assert r.status_code == 429 and "You have 4 searches running already." in r.text


def test_an_empty_query_or_a_stale_form_is_stopped_in_the_console(server, signed_in):
    s = signed_in("priya")
    assert find(s, "  ").status_code == 400 and not server.search_calls
    assert s.post("/search", data={"query": "credit", "csrf": "bad"}).status_code == 403 and not server.search_calls


# ------------------------------------------------------------------------------------------------------------------------- access
def test_why_shows_chains_as_sentences_and_escapes(server, signed_in):
    t = signed_in("root").get("/admin/access", params={"ask": "why", "principal": "mallory", "node": "ou=Risk,o=Bank", "permission": "READ"}).text
    assert "Not allowed:" in t and "Refused by:" in t and "Denies read at ou=Risk,o=Bank through a grant made directly" in t
    assert "Allows read at ou=Risk,o=Bank through membership of Risk team › Credit readers valid from 2027-01-01T00:00:00Z, for &lt;i&gt;audit&lt;/i&gt;, granted by root." in t
    assert server.access_calls[-1] == ("why", {"principal": "mallory", "node": "ou=Risk,o=Bank", "permission": "READ"})


def test_who_expands_a_group(server, signed_in):
    s = signed_in("root")
    t = s.get("/admin/access", params={"ask": "who", "node": "ou=Risk,o=Bank"}).text
    assert "Risk team" in t and "Show its members" in t
    t = s.get("/admin/access", params={"ask": "who", "node": "ou=Risk,o=Bank", "group": "risk-team"}).text
    assert "Ted &lt;b&gt;" in t and "Ted <b>" not in t and server.access_calls[-1][1]["group"] == "risk-team"


def test_what_with_as_of(server, signed_in):
    t = signed_in("root").get("/admin/access", params={"ask": "what", "principal": "ted", "validAt": "2027-01-01T00:00:00Z"}).text
    assert "Allowed: ou=Risk,o=Bank" in t and "Refused: ou=Secret,o=Bank" in t
    assert server.access_calls[-1][1]["validAt"] == "2027-01-01T00:00:00Z"


def test_access_refusals_are_the_servers_sentences(signed_in):
    r = signed_in("root").get("/admin/access", params={"ask": "why", "principal": "ted", "node": "cn=Nope,o=Bank"})
    assert r.status_code == 404 and "There is no node cn=Nope,o=Bank." in r.text
    r = signed_in("priya").get("/admin/access", params={"ask": "who", "node": "ou=Risk,o=Bank"})
    assert r.status_code == 403 and "Explaining access needs access.explain" in r.text


def test_search_switch_off_says_it_deletes_and_needs_a_reason(server, signed_in):
    s = signed_in("root")
    t = s.get("/admin/access", params={"index": "ou=Risk,o=Bank"}).text
    assert "Search is on at ou=Risk,o=Bank." in t and "deletes the passages" in t
    token = csrf_of(t)
    post = lambda **kw: s.post("/admin/access/indexing", data={"node": "ou=Risk,o=Bank", "action": "off", "reason": "retention ended", "csrf": token, **kw}, follow_redirects=False)
    assert post(understood="").status_code == 400 and post(reason="short", understood="yes").status_code == 400 and post(csrf="bad", understood="yes").status_code == 403
    assert not server.index_calls
    r = post(understood="yes")
    assert r.status_code == 303 and server.index_calls == [{"node": "ou=Risk,o=Bank", "indexed": False, "reason": "retention ended"}]
    assert "Search is off here. The passages were deleted." in s.get(r.headers["location"]).text


def test_turning_search_on_is_only_proposed(server, signed_in):
    server.search_off.add("ou=Risk,o=Bank")
    s = signed_in("root")
    t = s.get("/admin/access", params={"index": "ou=Risk,o=Bank"}).text
    assert "Search is off at ou=Risk,o=Bank." in t and "a second person approves" in t
    r = s.post("/admin/access/indexing", data={"node": "ou=Risk,o=Bank", "action": "on", "reason": "needed again now", "csrf": csrf_of(t)}, follow_redirects=False)
    assert r.status_code == 303 and server.index_calls[-1]["indexed"] is True
    assert "A second person approves it on the changes page" in s.get(r.headers["location"]).text


def test_indexing_refusals_for_a_reader_and_a_missing_node(signed_in):
    assert "Managing what is indexed needs search.manage" in signed_in("priya").get("/admin/access", params={"index": "ou=Risk,o=Bank"}).text
    assert "There is no node cn=Nope,o=Bank." in signed_in("root").get("/admin/access", params={"index": "cn=Nope,o=Bank"}).text
