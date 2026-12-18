# Copyright (c) 2026 Ashutosh Sinha. All rights reserved. Sūci UI. Proprietary: see LICENSE.
"""The shell, thin as drishti-console's: Sūci Server verifies sign-ins, keeps sessions and decides every menu; the console draws them."""
from fastapi.testclient import TestClient

from app.core import themes
from app.core.auth import COOKIE


def test_the_landing_page_carries_the_brand_slogan_and_hero(c):
    r = c.get("/")
    assert r.status_code == 200
    for text in ["Every answer has a", "Call Number.", "Find it.", "Prove it.", 'id="lpHero"', "suci-mark.svg", "Sign in", "Replay"]:
        assert text in r.text, text


def test_every_theme_is_offered_and_boots_before_paint(c):
    r = c.get("/")
    for t in themes.THEMES:
        assert f'data-theme-choice="{t["id"]}"' in r.text
        assert f'.swatch-{t["id"]}' in c.get("/static/css/suci.css").text
        assert f':root[data-theme="{t["id"]}"]' in c.get("/static/themes/suci-themes.css").text
    assert r.text.index("suci_theme-boot.js") < r.text.index("suci-themes.css"), "the theme is set before the styles load"
    boot = c.get("/static/js/suci_theme-boot.js").text
    assert all(t["id"] in boot for t in themes.THEMES)
    assert "startViewTransition" in c.get("/static/js/suci_shell.js").text


def test_the_themes_are_exactly_drishtis(c):
    """Owner's rule: complete uniformity with Drishti: the same ids, names, order and default."""
    assert [(t["id"], t["label"]) for t in themes.THEMES] == [
        ("terminal", "Terminal"), ("light", "Parchment"), ("blue", "Blue"), ("wallstreet", "Wall Street"), ("green", "Green"),
        ("crimson", "Crimson"), ("crimson-dark", "Crimson dark"), ("terminal-green", "Green Terminal"),
        ("terminal-crimson", "Crimson Terminal"), ("terminal-blue", "Blue Terminal"), ("simple", "Simple"), ("simple-dark", "Simple dark")]
    assert themes.DEFAULT_THEME == "terminal"
    assert 'data-default-theme="terminal"' in c.get("/").text


def test_the_server_verifies_the_password_and_the_console_says_so(c, server):
    r = c.post("/login", data={"user": "priya", "password": "nope-nope-nope"})
    assert r.status_code == 401 and "do not match" in r.text
    assert COOKIE not in r.cookies
    assert "POST /api/v1/auth/login" in server.calls


def test_the_menus_are_the_servers_decision(signed_in):
    reader = signed_in("priya").get("/home").text
    assert "Good to see you, Priya Raman" in reader and "Stacks" in reader and "Reading Rooms" in reader
    assert "Access explorer" not in reader, "the server gave a reader no Admin menu"
    assert 'class="dd-sep"' in reader, "a separator the server sent"
    admin = signed_in("root").get("/home").text
    assert "Access explorer" in admin and "Stacks" not in admin, "administrators get no content by default"


def test_sign_out_ends_the_session_on_the_server(signed_in, server):
    s = signed_in("priya")
    assert len(server.sessions) == 1
    out = s.post("/logout", follow_redirects=False)
    assert out.headers["location"] == "/?signedout=1"
    assert server.sessions == {}, "ended on the server: every console forgets it"
    assert s.get("/home", follow_redirects=False).status_code == 303


def test_a_session_ended_elsewhere_signs_you_out_here(signed_in, server):
    s = signed_in("priya")
    server.sessions.clear()                      # signed out on another console, or the user was disabled
    assert s.get("/home", follow_redirects=False).status_code == 303


def test_home_needs_a_session_and_a_forged_cookie_is_ignored(app, c):
    r = c.get("/home", follow_redirects=False)
    assert r.status_code == 303 and r.headers["location"].startswith("/login")
    forged = TestClient(app, cookies={COOKIE: "eyJ1IjoicHJpeWEiLCJqIjoieCIsIngiOjk5OTk5OTk5OTl9.0000"})
    assert forged.get("/home", follow_redirects=False).status_code == 303


def test_next_cannot_send_you_to_another_site(c):
    r = c.post("/login", data={"user": "priya", "password": "priya-long-password", "next": "//evil.example/x"}, follow_redirects=False)
    assert r.headers["location"] == "/home"


def test_a_signed_in_person_can_still_open_the_landing_page(signed_in):
    r = signed_in("priya").get("/")
    assert r.status_code == 200 and "Every answer has a" in r.text and "Sign out" in r.text


def test_when_the_server_is_down_sign_in_says_so(c, server):
    server.up = False
    r = c.post("/login", data={"user": "priya", "password": "priya-long-password"})
    assert r.status_code == 503 and "not answering" in r.text
