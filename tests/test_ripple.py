# Copyright (c) 2026 Ashutosh Sinha. All rights reserved. Sūci UI. Proprietary: see LICENSE.
"""The Semantic Diff and Impact Ripple screens (S16 §5): the console draws what the server returns, adds no count of its own, and what may not
be seen is the "Nothing here" page."""
import pytest

from tests.test_admin import csrf_of

VOL = {"volume": "cn=Credit Policy,ou=Risk,o=Bank", "from": "1", "to": "2"}


@pytest.mark.parametrize("path", ["/diff", "/tasks", "/tasks/t-1", "/ripples/c2", "/volumes/v-9/owner"])
def test_the_pages_need_a_sign_in(c, path):
    r = c.get(path, follow_redirects=False)
    assert r.status_code == 303 and r.headers["location"].startswith("/login?next=")


def test_a_diff_is_numbers_then_statements_then_text_with_the_reading_apart(server, signed_in):
    t = signed_in("priya").get("/diff", params=VOL).text
    assert t.index(">Numbers</h2>") < t.index(">Statements</h2>") < t.index(">Text</h2>") < t.index("Only the reading changed")
    assert "EUR 12000000" in t and "EUR 10000000" in t and "-2000000 (-16.67%)" in t and "coarse" in t
    assert "<del>12m</del>" in t and "<ins>&lt;10m&gt;</ins>" in t and "<b>Ann</b>" not in t
    assert "cursor=4" in t


@pytest.mark.parametrize("state, status, words", [("PENDING", 202, "Check again"), ("TOO_LARGE", 200, "too large to compare")])
def test_a_diff_that_is_not_ready_or_too_large(server, signed_in, state, status, words):
    server.diff_state = state
    r = signed_in("priya").get("/diff", params=VOL)
    assert r.status_code == status and words in r.text


def test_a_hidden_volume_is_nothing_here_and_a_bad_bound_is_a_sentence(signed_in):
    s = signed_in("priya")
    r = s.get("/diff", params={**VOL, "volume": "cn=Secret,o=Bank"})
    assert r.status_code == 404 and "Nothing here" in r.text
    r = s.get("/diff", params={**VOL, "from": "x"})
    assert r.status_code == 400 and "from is an Edition number" in r.text


def test_the_stacks_offer_a_comparison_of_a_volume(signed_in):
    s = signed_in("priya")
    t = s.get("/stacks", params={"under": VOL["volume"]}).text
    assert 'action="/diff"' in t and 'name="from" required value="1"' in t and 'name="to" required value="2"' in t
    t = s.get("/stacks", params={"under": VOL["volume"], "validAt": "2027-01-15T00:00:00Z"}).text
    assert "Compare that time with now" in t and 'value="2027-01-15T00:00:00Z"' in t


def test_tasks_and_a_notice_shown_new_then_marked_seen(server, signed_in):
    s = signed_in("priya")
    t = s.get("/tasks").text
    assert "/tasks/t-1" in t and "For the Shelf" in t and ">NEW<" in t
    assert "POST /api/v1/notices/an-1/seen" in server.calls
    assert ">NEW<" not in s.get("/tasks").text
    assert "No done tasks." in s.get("/tasks?state=done").text


def test_a_task_shows_the_change_and_closes_with_a_note(server, signed_in):
    s = signed_in("priya")
    t = s.get("/tasks/t-1").text
    assert "EUR 12000000" in t and "EUR 10000000" in t and "from=1&amp;to=2" in t and "/volumes/v-9/owner" in t
    assert "/shelves/sh-risk" in s.get("/tasks/t-2").text and "What changed" not in s.get("/tasks/t-2").text
    form = {"state": "DONE", "note": "Updated the procedure.", "csrf": csrf_of(t)}
    r = s.post("/tasks/t-1/close", data={**form, "csrf": "no"})
    assert r.status_code == 403 and server.tasks_db["t-1"]["state"] == "OPEN"
    r = s.post("/tasks/t-1/close", data=form, follow_redirects=False)
    assert r.status_code == 303 and server.tasks_db["t-1"]["note"] == "Updated the procedure."
    r = s.post("/tasks/t-1/close", data=form)
    assert r.status_code == 400 and "already closed" in r.text
    r = s.get("/tasks/nope")
    assert r.status_code == 404 and "Nothing here" in r.text


def test_the_edition_lists_the_affected_and_only_an_overseer_gets_the_run(server, signed_in):
    s = signed_in("priya")
    t = s.get("/editions/c2").text
    assert "Affected documents you can read" in t and "Limits Procedure" in t and "/ripples/" not in t
    assert "Affected documents" not in s.get("/editions/c1").text
    r = s.get("/ripples/c2")
    assert r.status_code == 404 and "Nothing here" in r.text
    r = signed_in("root").get("/ripples/c2")
    assert r.status_code == 200 and "Withheld" in r.text


def test_a_volume_owner_is_read_and_named(server, signed_in):
    s = signed_in("root")
    t = s.get("/volumes/v-9/owner").text
    assert "Volume&#39;s curators" in t or "Volume's curators" in t
    r = s.post("/volumes/v-9/owner", data={"kind": "person", "name": "ted", "csrf": csrf_of(t)}, follow_redirects=False)
    assert r.status_code == 303 and server.owner == {"owner": "PERSON", "person": "ted"}
    p = signed_in("priya")
    r = p.post("/volumes/v-9/owner", data={"kind": "curators", "csrf": csrf_of(p.get("/volumes/v-9/owner").text)})
    assert r.status_code == 403 and "content.curate" in r.text
    r = p.get("/volumes/other/owner")
    assert r.status_code == 404 and "Nothing here" in r.text
