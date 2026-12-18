# Copyright (c) 2026 Ashutosh Sinha. All rights reserved. Sūci UI. Proprietary: see LICENSE.
"""The shell: landing, themes, sign-in and sign-out, the signed-in home, and session cookies that cannot be forged."""
from fastapi.testclient import TestClient

from app import shell
from app.main import app

c = TestClient(app)


def signed_in() -> TestClient:
    s = TestClient(app)
    r = s.post("/login", data={"user": "demo", "password": "demo", "next": "/home"}, follow_redirects=False)
    assert r.status_code == 303 and r.headers["location"] == "/home"
    return s


def test_the_landing_page_carries_the_brand_slogan_and_hero():
    r = c.get("/")
    assert r.status_code == 200
    for text in ["Every answer has a", "Call Number.", "Find it.", "Prove it.", 'id="lpHero"', "suci-mark.svg", "Sign in", "Replay"]:
        assert text in r.text, text


def test_every_theme_is_offered_and_boots_before_paint():
    r = c.get("/")
    for t in shell.THEMES:
        assert f'data-theme-choice="{t["id"]}"' in r.text
        assert f'.swatch-{t["id"]}' in c.get("/static/css/suci.css").text
        assert f':root[data-theme="{t["id"]}"]' in c.get("/static/themes/suci-themes.css").text
    assert r.text.index("suci_theme-boot.js") < r.text.index("suci-themes.css"), "the theme is set before the styles load"
    boot = c.get("/static/js/suci_theme-boot.js").text
    assert all(t["id"] in boot for t in shell.THEMES)
    assert "startViewTransition" in c.get("/static/js/suci_shell.js").text


def test_wrong_password_is_refused_and_says_so():
    r = c.post("/login", data={"user": "demo", "password": "nope"})
    assert r.status_code == 401 and "do not match" in r.text
    assert shell.COOKIE not in r.cookies


def test_sign_in_opens_home_with_menus_and_sign_out_ends_it():
    s = signed_in()
    r = s.get("/home")
    assert r.status_code == 200
    for text in ["Good to see you, Demo", "Reading Rooms", "Graph explorer", "Access explorer", "as of", "Sign out", 'class="avatar"']:
        assert text in r.text, text
    out = s.post("/logout", follow_redirects=False)
    assert out.headers["location"] == "/?signedout=1"
    assert s.get("/home", follow_redirects=False).status_code == 303


def test_home_needs_a_session_and_a_forged_cookie_is_ignored():
    r = c.get("/home", follow_redirects=False)
    assert r.status_code == 303 and r.headers["location"].startswith("/login")
    forged = TestClient(app, cookies={shell.COOKIE: "eyJ1IjoiZGVtbyIsImV4cCI6OTk5OTk5OTk5OX0.0000"})
    assert forged.get("/home", follow_redirects=False).status_code == 303


def test_next_cannot_send_you_to_another_site():
    r = c.post("/login", data={"user": "demo", "password": "demo", "next": "//evil.example/x"}, follow_redirects=False)
    assert r.headers["location"] == "/home"


def test_the_themes_are_exactly_drishtis():
    """Owner's rule: complete uniformity with Drishti: the same ids, names, order and default."""
    assert [(t["id"], t["label"]) for t in shell.THEMES] == [
        ("terminal", "Terminal"), ("light", "Parchment"), ("blue", "Blue"), ("wallstreet", "Wall Street"), ("green", "Green"),
        ("crimson", "Crimson"), ("crimson-dark", "Crimson dark"), ("terminal-green", "Green Terminal"),
        ("terminal-crimson", "Crimson Terminal"), ("terminal-blue", "Blue Terminal"), ("simple", "Simple"), ("simple-dark", "Simple dark")]
    assert shell.DEFAULT_THEME == "terminal"
    assert 'data-default-theme="terminal"' in c.get("/").text


def test_a_signed_in_person_can_still_open_the_landing_page():
    s = signed_in()
    r = s.get("/")
    assert r.status_code == 200 and "Every answer has a" in r.text and "Sign out" in r.text
