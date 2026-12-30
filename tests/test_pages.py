# Copyright (c) 2026 Ashutosh Sinha. All rights reserved. Sūci UI. Proprietary: see LICENSE.
"""Every link in the menus leads somewhere: a built page, a page saying which sprint builds it, or a proper "not found"."""


def test_planned_pages_are_marked_in_the_menu_and_on_home(signed_in):
    s = signed_in("priya")
    home = s.get("/home").text
    assert 'class="dd-item planned"' in home and "Sprint 19" in home
    assert 'class="tile planned"' in home
    assert 'class="dd-item" role="menuitem" href="/stacks"' in home          # not marked planned by the server: drawn as built


def test_a_planned_page_says_what_and_when_instead_of_failing(signed_in):
    r = signed_in("priya").get("/receipts")
    assert r.status_code == 200 and "coming in Sprint 19" in r.text and "Answer Receipts" in r.text and "Verify and replay" in r.text
    assert "coming in Sprint" not in signed_in("root").get("/search").text and "coming in Sprint" not in signed_in("root").get("/admin/access").text   # both are built now


def test_a_planned_page_outside_your_card_is_not_found(signed_in):
    r = signed_in("priya").get("/rooms-of-nobody")                            # not in priya's shell
    assert r.status_code == 404 and "Nothing here" in r.text


def test_unknown_pages_are_a_proper_page(signed_in, c):
    r = signed_in("priya").get("/no-such-page")
    assert r.status_code == 404 and "Nothing here" in r.text and "<html" in r.text
    assert c.get("/no-such-page").status_code == 404
    r = c.get("/admin/access", follow_redirects=False)
    assert r.status_code == 303 and r.headers["location"] == "/login?next=%2Fadmin%2Faccess"


def test_my_account_shows_what_the_server_says(signed_in, c):
    r = signed_in("root").get("/account")
    assert r.status_code == 200 and "Platform Admin" in r.text and "role.assign" in r.text and 'id="access"' in r.text
    assert c.get("/account", follow_redirects=False).status_code == 303
