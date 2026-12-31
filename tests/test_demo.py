# Copyright (c) 2026 Ashutosh Sinha. All rights reserved. Sūci UI. Proprietary: see LICENSE.
"""S18: under the server's demo mark the console shows "Demo data" on every page, signed in or out, the sign-in page lists the demo people
and their roles (never a password), and an export says so in a header; without the mark none of it is there."""


def test_without_the_mark_there_is_no_banner_and_no_list(c, signed_in):
    r = c.get("/login")
    assert r.status_code == 200
    assert "data-demo" not in r.text and "data-demo-people" not in r.text
    assert "data-demo" not in signed_in("priya").get("/home").text


def test_under_the_mark_every_page_says_demo_data_and_the_sign_in_page_lists_people_not_passwords(c, server, signed_in):
    server.demo = True
    r = c.get("/login")
    assert "data-demo" in r.text and "Demo data" in r.text
    assert "data-demo-people" in r.text and "priya" in r.text and "reader" in r.text
    rows = r.text.split("data-demo-people", 1)[1].split("<tbody>", 1)[1].split("</tbody>", 1)[0]
    assert "password" not in rows.lower() and "kit-made" not in rows
    s = signed_in("priya")
    for path in ("/home", "/search"):
        assert "data-demo" in s.get(path).text, path


def test_the_tour_page_lists_twelve_stops_only_under_the_mark(server, signed_in):
    s = signed_in("priya")
    assert s.get("/tour").status_code == 404
    server.demo = True
    r = s.get("/tour")
    assert r.status_code == 200 and r.text.count("Open the screen") == 12
