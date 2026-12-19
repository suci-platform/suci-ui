# Copyright (c) 2026 Ashutosh Sinha. All rights reserved. Sūci UI. Proprietary: see LICENSE.
"""Hold Shelf: drawn from the server's answers; actions appear only when the server's `you` flags allow; Release and Withdraw go through a
confirm page; the server's one-sentence refusals are shown as they are."""
from tests.test_admin import csrf_of

VOL = "cn=Credit Policy,ou=Risk,o=Bank"
H1 = {"id": "h-1"}


def test_hold_shelf_needs_a_sign_in(c):
    for path in ("/holdshelf", "/holdshelf/hold?id=h-1"):
        r = c.get(path, follow_redirects=False)
        assert r.status_code == 303 and r.headers["location"].startswith("/login?next=")


def test_choosing_a_node_then_listing_its_holds(signed_in):
    s = signed_in("root")
    t = s.get("/holdshelf").text
    assert "o=Bank" in t and "Show holds" in t and "Holds under" not in t
    t = s.get("/holdshelf", params={"under": VOL}).text
    assert "Credit Policy" in t and "Credit Policy 3" in t and "SHACL" in t and "2027-03-02 09:30" in t and "1.0.0" in t
    assert "/holdshelf/hold?id=h-1" in t and "Credit Policy 4" in t


def test_a_hold_page_escapes_a_script_in_the_report(server, signed_in):
    server.holds_db["h-1"]["report"] = "<script>alert(1)</script> sh:message \"x\" ."
    t = signed_in("root").get("/holdshelf/hold", params=H1).text
    assert "<script>alert(1)</script>" not in t and "&lt;script&gt;alert(1)&lt;/script&gt;" in t and "<pre" in t
    assert server.holds_db["h-1"]["reportSha256"] in t and "Bindings used" in t and "https://onto.example/risk/1.0.0" in t


def test_buttons_are_hidden_without_the_servers_flags(server, signed_in):
    server.hold_flags = {"revalidate": False, "release": False}
    t = signed_in("root").get("/holdshelf/hold", params=H1).text
    assert "Revalidate" not in t and "Release" not in t and "Withdraw" not in t and "needs the holdshelf" in t
    server.hold_flags = {"revalidate": True, "release": False}
    t = signed_in("root").get("/holdshelf/hold", params=H1).text
    assert "Revalidate" in t and "Release" not in t and "Withdraw" not in t


def test_release_shows_a_confirm_page_first_and_confirm_performs_it(server, signed_in):
    s = signed_in("root")
    page = s.get("/holdshelf/hold", params=H1).text
    r = s.post("/holdshelf/confirm", data={"id": "h-1", "action": "release", "reason": "curator reviewed the report", "csrf": csrf_of(page)})
    assert r.status_code == 200 and "Release: confirm" in r.text and "curator reviewed the report" in r.text and "Cancel" in r.text
    assert not server.hold_calls, "the confirm page changes nothing"
    done = s.post("/holdshelf/act", data={"id": "h-1", "action": "release", "reason": "curator reviewed the report", "csrf": csrf_of(r.text)},
                  follow_redirects=False)
    assert done.status_code == 303 and "done=released" in done.headers["location"]
    assert server.hold_calls == [{"id": "h-1", "action": "release", "body": {"reason": "curator reviewed the report"}}]
    assert server.holds_db["h-1"]["resolution"] == "RELEASED"
    t = s.get(done.headers["location"]).text
    assert "RELEASED" in t and "curator reviewed the report" in t and "read-only" in t and "Revalidate" not in t, "a resolved hold is shown read-only"
    assert "Credit Policy 3" not in s.get("/holdshelf", params={"under": VOL}).text, "and is off the shelf list"


def test_a_short_reason_is_refused_in_the_console(server, signed_in):
    s = signed_in("root")
    token = csrf_of(s.get("/holdshelf/hold", params=H1).text)
    for step in ("confirm", "act"):
        r = s.post(f"/holdshelf/{step}", data={"id": "h-1", "action": "withdraw", "reason": "too short", "csrf": token})
        assert r.status_code == 400 and "at least 10 characters" in r.text
    assert not server.hold_calls


def test_the_servers_403_sentence_is_shown_for_releasing_your_own_upload(server, signed_in):
    s = signed_in("root")
    token = csrf_of(s.get("/holdshelf/hold", params={"id": "h-2"}).text)
    r = s.post("/holdshelf/act", data={"id": "h-2", "action": "release", "reason": "I am sure it is fine", "csrf": token})
    assert r.status_code == 403 and "you uploaded this Edition, so someone else must release it" in r.text
    assert server.holds_db["h-2"]["resolution"] is None


def test_revalidate_passes_or_says_it_still_fails(server, signed_in):
    s = signed_in("root")
    token = csrf_of(s.get("/holdshelf/hold", params=H1).text)
    r = s.post("/holdshelf/revalidate", data={"id": "h-2", "csrf": token})
    assert r.status_code == 200 and "still does not pass" in r.text
    done = s.post("/holdshelf/revalidate", data={"id": "h-1", "csrf": token}, follow_redirects=False)
    assert done.status_code == 303 and "done=revalidated" in done.headers["location"] and server.holds_db["h-1"]["resolution"] == "REVALIDATED"


def test_a_forged_form_changes_nothing(server, signed_in):
    s = signed_in("root")
    for path, data in (("act", {"action": "release", "reason": "long enough reason"}), ("confirm", {"action": "release", "reason": "long enough reason"}),
                       ("revalidate", {})):
        assert s.post(f"/holdshelf/{path}", data={"id": "h-1", "csrf": "forged", **data}).status_code == 403
    assert not server.hold_calls


def test_an_unknown_node_or_hold_is_a_plain_not_found_and_a_reader_is_refused(signed_in):
    s = signed_in("root")
    r = s.get("/holdshelf", params={"under": "ou=Nowhere,o=Bank"})
    assert r.status_code == 404 and "Not found" in r.text
    assert s.get("/holdshelf/hold", params={"id": "nope"}).status_code == 404


def test_a_shredded_hold_says_the_report_was_erased(server, signed_in):
    server.holds_db["h-1"]["report"] = None
    t = signed_in("root").get("/holdshelf/hold", params=H1).text
    assert "report was erased when the Edition was shredded" in t and server.holds_db["h-1"]["reportSha256"] in t and "<pre" not in t
    r = signed_in("priya").get("/holdshelf/hold", params=H1)
    assert r.status_code == 403 and "holdshelf.review" in r.text
