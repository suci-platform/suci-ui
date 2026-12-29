# Copyright (c) 2026 Ashutosh Sinha. All rights reserved. Sūci UI. Proprietary: see LICENSE.
"""Change feed, Library Exam (read-only) and model cards in Approvals: drawn from the server's answers; nothing is counted; what a person may
not see is the "Nothing here" page; the server's one-sentence refusals are shown as they are."""
import re

from tests.test_admin import csrf_of


def test_the_pages_need_a_sign_in(c):
    for path in ("/feed", "/feed?cursor=c1", "/library-exam", "/library-exam/card?id=card-1", "/library-exam/run?id=run-1", "/library-exam/report?id=run-1"):
        r = c.get(path, follow_redirects=False)
        assert r.status_code == 303 and r.headers["location"].startswith("/login?next=")


def _start(s, **data):
    return s.post("/feed/start", data={"csrf": csrf_of(s.get("/feed").text), **data})


def test_opening_the_feed_page_starts_nothing(server, signed_in):
    t = signed_in("priya").get("/feed").text
    assert "Start following" in t and "Load more" not in t and not server.feed_calls


def test_following_shows_newest_first_and_loads_more_with_the_cursor(server, signed_in):
    s = signed_in("priya")
    t = _start(s, under=" ou=Risk,o=Bank ", kinds=["volume.edition.changed", "superseded"]).text
    assert server.feed_calls[0] == {"under": "ou=Risk,o=Bank", "kinds": "volume.edition.changed,superseded"}
    assert t.index("2027-03-02 10:00:00") < t.index("2027-03-01 10:00:00"), "newest first"
    assert "Edition 1 to 2" in t and "you no longer see an Edition" in t
    href = re.search(r'href="(/feed\?cursor=c1[^"]*)"', t).group(1).replace("&amp;", "&")
    nxt = s.get(href).text
    assert server.feed_calls[1] == {"cursor": "c1", "under": "ou=Risk,o=Bank", "kinds": "volume.edition.changed,superseded"}
    assert "Nothing new since the last page." in nxt and "cursor=c2" in nxt
    r = s.post("/feed/stop", data={"csrf": csrf_of(nxt), "cursor": "c2"}, follow_redirects=False)
    assert r.status_code == 303 and server.feed_closed == ["c2"]


def test_the_feeds_refusals(server, signed_in):
    s = signed_in("priya")
    r = _start(s, under="ou=Secret,o=Bank")
    assert r.status_code == 404 and "There is no node ou=Secret,o=Bank." in r.text
    r = s.get("/feed", params={"cursor": "closed"})
    assert r.status_code == 410 and "This feed was closed: start a new one." in r.text
    assert s.post("/feed/start", data={"csrf": "forged"}).status_code == 403
    assert s.post("/feed/stop", data={"csrf": "forged", "cursor": "c1"}).status_code == 403 and not server.feed_closed


def test_a_reader_gets_nothing_here_for_the_library_exam(signed_in):
    s = signed_in("priya")
    for path in ("/library-exam", "/library-exam/card?id=card-2", "/library-exam/run?id=run-1", "/library-exam/report?id=run-1"):
        r = s.get(path)
        assert r.status_code == 404 and "Nothing here" in r.text and "exam.run" not in r.text, path


def test_cards_history_runs_and_report(server, signed_in):
    s = signed_in("root")
    t = s.get("/library-exam").text
    assert "e5-small" in t and "/library-exam/card?id=card-2" in t and "/library-exam/run?id=run-1" in t
    t = s.get("/library-exam/card", params={"id": "card-2"}).text
    assert "History" in t and "/library-exam/card?id=card-1" in t and "/library-exam/run?id=run-1" in t
    assert "<script>alert(1)</script>" not in t and "&lt;script&gt;" in t
    t = s.get("/library-exam/run", params={"id": "run-1"}).text
    assert "PASSED" in t and "/library-exam/report?id=run-1" in t
    t = s.get("/library-exam/report", params={"id": "run-1"}).text
    assert "a" * 64 in t and "# Report" in t and "node-1" in t
    server.report_readable = False
    r = s.get("/library-exam/report", params={"id": "run-1"})
    assert r.status_code == 404 and "There is no report of this run that you may read." in r.text
    assert s.get("/library-exam/card", params={"id": "nope"}).status_code == 404


def test_a_model_card_change_shows_the_card_and_its_runs(server, signed_in):
    t = signed_in("root").get("/admin/approvals/change", params={"id": "chg-card"}).text
    assert "Model card · e5-small version 2" in t and "Intended use" in t and "/library-exam/run?id=run-1" in t
    assert "/library-exam/card?id=card-2" in t and "Approve" in t
