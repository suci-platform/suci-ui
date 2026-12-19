# Copyright (c) 2026 Ashutosh Sinha. All rights reserved. Sūci UI. Proprietary: see LICENSE.
"""Sign-in with the organisation's provider (Entra ID, Okta, Ping): the server checks everything; the console carries the person there
and back, and makes sure the browser that comes back is the one that left."""
from urllib.parse import parse_qs, urlparse


def go(c, next="/admin/roles"):
    r = c.get("/login/oidc", params={"next": next}, follow_redirects=False)
    assert r.status_code == 303 and r.headers["location"].startswith("https://idp.example/authorize?")
    return parse_qs(urlparse(r.headers["location"]).query)["state"][0]


def test_the_button_shows_only_when_the_server_offers_it(c, server):
    assert "Sign in with Test Entra ID" in c.get("/login").text
    server.oidc = False
    assert "Sign in with" not in c.get("/login").text


def test_there_and_back_opens_a_session_and_returns_where_they_were_going(c, server):
    state = go(c)
    r = c.get("/login/oidc/callback", params={"state": state, "code": "good"}, follow_redirects=False)
    assert r.status_code == 303 and r.headers["location"] == "/admin/roles"
    assert "suci_session" in r.cookies and c.get("/home").status_code == 200 and "Priya" in c.get("/home").text
    assert "POST /api/v1/auth/sessions" in server.calls


def test_a_callback_in_another_browser_is_refused(app, c, server):
    from fastapi.testclient import TestClient
    state = go(c)
    other = TestClient(app)                                     # someone else's browser, sent a link with this state and a code
    r = other.get("/login/oidc/callback", params={"state": state, "code": "good"}, follow_redirects=False)
    assert r.status_code == 400 and "did not start in this browser" in r.text and "suci_session" not in r.cookies
    assert "POST /api/v1/auth/oidc/finish" not in server.calls


def test_refusals_are_explained(c):
    state = go(c)
    r = c.get("/login/oidc/callback", params={"state": state, "code": "stranger"})
    assert r.status_code == 403 and "not known to Sūci yet" in r.text
    r = c.get("/login/oidc/callback", params={"error": "access_denied", "error_description": "The user cancelled"})
    assert r.status_code == 401 and "The user cancelled" in r.text


def test_a_state_works_once(c):
    state = go(c)
    assert c.get("/login/oidc/callback", params={"state": state, "code": "good"}, follow_redirects=False).status_code == 303
    c.cookies.clear()
    go(c)                                                                   # a new start sets a new cookie...
    r = c.get("/login/oidc/callback", params={"state": state, "code": "good"})  # ...which does not match the old state
    assert r.status_code == 400


def test_never_back_to_another_site(c):
    state = go(c, next="//evil.example/")
    r = c.get("/login/oidc/callback", params={"state": state, "code": "good"}, follow_redirects=False)
    assert r.headers["location"] == "/home"
