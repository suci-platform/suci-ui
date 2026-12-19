# Copyright (c) 2026 Ashutosh Sinha. All rights reserved. Sūci UI. Proprietary: see LICENSE.
"""Stacks and the Receiving Dock: drawn from the server's answers; forms carry a session-bound token; uploads go through to the Dock."""
from tests.test_admin import csrf_of

VOL = "cn=Credit Policy,ou=Risk,o=Bank"


def test_stacks_need_a_sign_in(c):
    for path in ("/stacks", "/dock", "/dock/acq-3"):
        r = c.get(path, follow_redirects=False)
        assert r.status_code == 303 and r.headers["location"].startswith("/login?next=")


def test_browsing_shows_what_the_server_says_with_what_you_may_do(signed_in):
    s = signed_in("priya")
    home = s.get("/stacks")
    assert home.status_code == 200 and 'href="/stacks?under=o%3DBank"' in home.text
    wing = s.get("/stacks", params={"under": "ou=Risk,o=Bank"})
    assert "Credit Policy" in wing.text and "Object Lock 2555 days" in wing.text and "encrypted" in wing.text
    assert "Add under" not in wing.text, "a reader is not offered the form; the server would refuse it anyway"
    vol = s.get("/stacks", params={"under": VOL})
    assert "@2" in vol.text and "from 2027-03-01" in vol.text, "a Volume lists its Editions, newest first, with their windows"
    assert "Upload a new Edition" not in vol.text and "needs a writer role" in vol.text
    assert s.get("/stacks", params={"under": "ou=Nowhere,o=Bank"}).status_code == 404


def test_a_library_can_be_added_by_whoever_manages_the_directory(signed_in):
    assert "Add a Library" in signed_in("root").get("/stacks").text
    assert "Add a Library" not in signed_in("priya").get("/stacks").text


def test_only_what_the_server_allows_is_offered(signed_in):
    s = signed_in("root")
    lib = s.get("/stacks", params={"under": "o=Bank"}).text.split('action="/stacks/new"')[1].split("</select>")[0]
    assert '<option value="WING"' in lib and "VOLUME" not in lib, "a Library holds Wings only"
    assert "VOLUME" in s.get("/stacks", params={"under": "ou=Risk,o=Bank"}).text.split('action="/stacks/new"')[1].split("</select>")[0]


def test_adding_a_node_names_it_from_its_name(server, signed_in):
    s = signed_in("root")
    token = csrf_of(s.get("/stacks", params={"under": "ou=Risk,o=Bank"}).text)
    r = s.post("/stacks/new", data={"name": "Market, Liquidity", "type": "VOLUME", "under": "ou=Risk,o=Bank", "csrf": token}, follow_redirects=False)
    assert r.status_code == 303 and "done=created" in r.headers["location"]
    assert server.made[-1]["rdn"] == "cn=Market\\, Liquidity", "RFC 4514 escapes"
    assert server.made[-1]["Idempotency-Key"], "every write carries an Idempotency-Key, so a failover retry takes effect once"
    bad = s.post("/stacks/new", data={"name": "X", "type": "VOLUME", "under": "ou=Risk,o=Bank", "csrf": "forged"})
    assert bad.status_code == 403 and "expired" in bad.text


def test_an_upload_goes_to_the_dock_and_its_page_follows_it(server, signed_in):
    s = signed_in("root")
    page = s.get("/stacks", params={"under": VOL})
    assert "Upload a new Edition" in page.text and "becomes Edition @3" in page.text
    r = s.post("/stacks/upload", data={"under": VOL, "classification": "CONFIDENTIAL", "effective_at": "2027-04-01T09:30", "csrf": csrf_of(page.text)},
               files={"file": ("policy.md", b"# Credit Policy\n", "text/markdown")}, follow_redirects=False)
    assert r.status_code == 303 and r.headers["location"] == "/dock/acq-3"
    up = server.uploads[-1]
    assert up["body"] == b"# Credit Policy\n" and up["type"] == "text/markdown" and up["key"]
    assert up["params"] == {"volume": VOL, "fileName": "policy.md", "classification": "CONFIDENTIAL", "effectiveAt": "2027-04-01T09:30:00Z"}
    one = s.get("/dock/acq-3")
    assert one.status_code == 200 and "Following its progress" in one.text and "arrives in Sprint 8" in one.text and "on suci-1" in one.text
    assert s.get("/dock/acq-3/progress").json()["state"] == "RUNNING"
    dock = s.get("/dock")
    assert "@3" in dock.text and "1 running" in dock.text


def test_an_empty_or_unauthorised_upload_is_refused_plainly(signed_in):
    s = signed_in("root")
    token = csrf_of(s.get("/stacks", params={"under": VOL}).text)
    r = s.post("/stacks/upload", data={"under": VOL, "csrf": token}, files={"file": ("empty.md", b"", "text/markdown")})
    assert r.status_code == 400 and "empty" in r.text
    p = signed_in("priya")
    r = p.post("/stacks/upload", data={"under": VOL, "csrf": csrf_of(p.get("/account/keys").text)}, files={"file": ("x.md", b"x", "text/markdown")})
    assert r.status_code == 403 and "content.write" in r.text, "the server's refusal, shown"
    assert p.get("/dock/acq-3").status_code == 404 and "Nothing yet" in p.get("/dock").text


def test_the_upload_form_states_the_servers_limit_and_never_predicts_a_version_for_a_writer(signed_in):
    page = signed_in("root").get("/stacks", params={"under": VOL}).text
    assert "Up to 16 MB." in page                                       # the server's limit, not the console's 100 MB
    assert "Edition @3" in page                                         # root curates here: the next number is theirs to know
