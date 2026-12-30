# Copyright (c) 2026 Ashutosh Sinha. All rights reserved. Sūci UI. Proprietary: see LICENSE.
"""Reading Rooms and the Time Machine: every pane is the server's door with the Shelf and the pair; what a person may not see is the
"Nothing here" page; a server without a Librarian has no Librarian pane; the answer is plain text with the console's own citation links."""
import pytest

from tests.test_admin import csrf_of

PAIR = {"validAt": "2027-03-01T10:00:00Z", "knownAt": "2027-03-02T10:00:00Z"}
AS_OF = "validAt=2027-03-01T10%3A00%3A00Z&amp;knownAt=2027-03-02T10%3A00%3A00Z"


def _ask(s, question="What are the limits?", shelf="sh-risk", headers=None, **data):
    token = csrf_of(s.get("/rooms/sh-risk").text)
    return s.post(f"/rooms/{shelf}/ask", data={"csrf": token, "question": question, "askKey": "k1", **data}, headers=headers or {})


@pytest.mark.parametrize("path", ["/rooms", "/rooms/sh-risk", "/time-machine", "/editions/c2", "/editions/c2/content"])
def test_the_pages_need_a_sign_in(c, path):
    r = c.get(path, follow_redirects=False)
    assert r.status_code == 303 and r.headers["location"].startswith("/login?next=")


def test_the_rooms_list_and_its_fallback_to_shelves(server, signed_in):
    s = signed_in("priya")
    t = s.get("/rooms", params=PAIR).text
    assert "Model Risk room" in t and f"/rooms/sh-risk?{AS_OF}" in t and "cursor=r2" in t
    server.rooms_api = False
    t = s.get("/rooms").text
    assert "/rooms/sh-mine" in t and "My reading" in t


def test_a_room_has_three_panes_each_on_the_shelf_and_the_pair(server, signed_in):
    s = signed_in("priya")
    t = s.get("/rooms/sh-risk", params=PAIR).text
    assert "Credit Policy" in t and 'id="explorer"' in t and 'data-shelf="sh-risk"' in t and 'id="ask"' in t
    assert 'data-valid-at="2027-03-01T10:00:00Z"' in t and 'data-iri=""' in t and "As of <b" in t
    assert server.shelf_calls[-1]["params"] == PAIR
    server.librarian = None
    assert server.asked == []


@pytest.mark.parametrize("path", ["/rooms/sh-hidden", "/rooms/no-such"])
def test_a_hidden_room_is_nothing_here(server, signed_in, path):
    s = signed_in("priya")
    r = s.get(path)
    assert r.status_code == 404 and "Nothing here" in r.text
    r = _ask(s, shelf=path.rsplit("/", 1)[1])
    assert r.status_code == 404 and "Nothing here" in r.text


@pytest.mark.parametrize("status", [404, 501])
def test_without_a_librarian_there_is_no_pane(server, signed_in, status):
    s = signed_in("priya")
    token = csrf_of(s.get("/rooms/sh-risk").text)
    server.librarian = status
    t = s.get("/rooms/sh-risk").text
    assert 'id="ask"' not in t and "suci_librarian" not in t and "room-two" in t and 'id="explorer"' in t
    r = s.post("/rooms/sh-risk/ask", data={"csrf": token, "question": "q", "askKey": "k"})
    assert r.status_code == 200 and 'id="ask"' not in r.text


def test_a_chosen_member_starts_the_graph_at_its_edition(server, signed_in):
    s = signed_in("priya")
    t = s.get("/rooms/sh-risk", params={"member": server.VOL, "card": "c2", **PAIR}).text
    assert f'data-iri="{server.EX}ed2"' in t and ("list", {"volume": server.VOL, **PAIR}) in server.as_of_calls
    t = s.get("/rooms/sh-risk", params={"member": server.VOL, "card": "c-other"}).text
    assert 'data-iri=""' in t and "no graph that can be shown" in t


def test_an_answer_is_plain_text_with_the_consoles_own_citations(server, signed_in):
    s = signed_in("priya")
    t = _ask(s).text
    assert server.asked == [{"shelf": "sh-risk", "question": "What are the limits?", "askKey": "k1"}]
    assert "&lt;b&gt;yearly&lt;/b&gt; [link](http://evil)." in t and "<b>yearly</b>" not in t and '<a href="http://evil' not in t
    assert 'action="/editions/c2"' in t and 'value="limits are reviewed yearly"' in t and "[1]" in t
    assert "<img src=x>" not in t and "Not sent to the model" in t and "may contain instructions" in t and "<mark>limits</mark>" in t
    assert f"data-iri=\"{server.EX}n2\"" in t and "Answered as of" not in t


def test_an_as_of_question_carries_the_pair_and_says_so(server, signed_in):
    s = signed_in("priya")
    t = _ask(s, **PAIR).text
    assert server.asked[-1] == {"shelf": "sh-risk", "question": "What are the limits?", "askKey": "k1", **PAIR}
    assert "Answered as of 2027-03-01T00:00:00Z, as known at 2027-03-02T00:00:00Z" in t
    assert 'name="knownAt" value="2027-03-02T00:00:00Z"' in t          # a citation opens at the answer's recorded pair


def test_refusals_are_one_sentence(server, signed_in):
    s = signed_in("priya")
    assert "found nothing you may read on this Shelf" in _ask(s, question="nothing?").text
    server.ask_error = (429, "SUC-1029", "Your daily questions are used up until 00:00 UTC.")
    r = _ask(s)
    assert r.status_code == 429 and "used up until 00:00 UTC." in r.text and "What are the limits?" in r.text
    assert _ask(s, question="  ").status_code == 400 and _ask(s, question="x" * 1001).status_code == 400
    assert s.post("/rooms/sh-risk/ask", data={"csrf": "forged", "question": "q"}).status_code == 403


def test_the_script_gets_only_the_exchange(server, signed_in):
    s = signed_in("priya")
    r = _ask(s, headers={"X-Fragment": "1"})
    assert r.status_code == 200 and "<html" not in r.text and 'class="exchange"' in r.text
    token = csrf_of(s.get("/rooms/sh-risk").text)
    server.librarian = 501
    assert s.post("/rooms/sh-risk/ask", data={"csrf": token, "question": "q"}, headers={"X-Fragment": "1"}).status_code == 404


def test_the_edition_door_shows_text_and_marks_the_quote(server, signed_in):
    s = signed_in("priya")
    token = csrf_of(s.get("/rooms/sh-risk").text)
    r = s.post("/editions/c2", data={"csrf": token, "quote": "limits are reviewed yearly", **PAIR})
    assert r.status_code == 200 and '<mark id="cited">limits are reviewed yearly</mark>' in r.text and "<script>alert(9)" not in r.text
    assert server.as_of_calls[-1] == ("c2", PAIR)
    assert "were not found" in s.post("/editions/c2", data={"csrf": token, "quote": "no such words"}).text
    assert "not plain text" in s.get("/editions/c-pdf").text
    d = s.get("/editions/c2/content")
    assert d.headers["content-disposition"].startswith("attachment") and d.headers["x-content-type-options"] == "nosniff"
    for path in ("/editions/c-gone", "/editions/c-gone/content"):
        r = s.get(path)
        assert r.status_code == 404 and "Nothing here" in r.text


def test_the_time_machine_carries_the_pair(signed_in):
    t = signed_in("priya").get("/time-machine", params={"validAt": "2027-03-01T10:00", "knownAt": "2027-03-02T10:00"}).text
    assert "data-scrubber" in t and 'value="2027-03-01T10:00:00"' in t
    for href in ("/stacks", "/search", "/graph", "/graph/explore", "/shelves", "/rooms"):
        assert f'href="{href}?{AS_OF}"' in t, href


def test_stacks_as_of_with_the_volumes_marks(server, signed_in):
    s = signed_in("root")
    t = s.get("/stacks", params={"under": server.VOL}).text
    assert "Upload a new Edition" in t and "@1 · 2027-01-01" in t and "Only the latest marks" in t and "As of <b" not in t
    assert "validAt=2027-01-01T00%3A00%3A00.123456Z&amp;knownAt=2027-01-01T00%3A00%3A00.123456Z" in t
    t = s.get("/stacks", params={"under": server.VOL, **PAIR}).text
    assert ("list", {"volume": server.VOL, **PAIR}) in server.as_of_calls and f"/editions/c2?{AS_OF}" in t
    assert "Uploads are off" in t and 'action="/stacks/upload"' not in t and f"under=ou%3DRisk%2Co%3DBank&amp;{AS_OF}" in t
    server.as_of_busy = True
    r = s.get("/stacks", params={"under": server.VOL, **PAIR})
    assert r.status_code == 429 and "already running" in r.text
    assert "@1 · " not in s.get("/stacks", params={"under": "ou=Risk,o=Bank"}).text


def test_graph_pages_pass_the_shelf_and_the_pair(server, signed_in):
    s = signed_in("priya")
    iri = server.EX + "n1"
    t = s.get("/graph/node", params={"iri": iri, "shelf": "sh-risk", **PAIR}).text
    assert server.node_calls[-1] == {"iri": iri, "dir": "both", "shelf": "sh-risk", **PAIR}
    assert f"n2&amp;shelf=sh-risk&amp;{AS_OF}" in t
    for path in ("/graph/explore/data", "/graph/explore/expand"):
        s.get(path, params={"iri": iri, "group": "t:QQ", "shelf": "sh-risk", **PAIR})
        assert {k: server.explore_calls[-1][1][k] for k in ("shelf", "validAt", "knownAt")} == {"shelf": "sh-risk", **PAIR}
    assert 'data-shelf="sh-risk"' in s.get("/graph/explore", params={"iri": iri, "shelf": "sh-risk"}).text


def test_search_and_shelves_carry_the_pair(server, signed_in):
    s = signed_in("priya")
    assert 'value="2027-03-01T10:00:00"' in s.get("/search", params=PAIR).text
    assert f"/shelves/sh-risk?tab=graph&amp;{AS_OF}" in s.get("/shelves/sh-risk", params=PAIR).text
    assert f"/shelves/sh-risk?{AS_OF}" in s.get("/shelves", params=PAIR).text
