# Copyright (c) 2026 Ashutosh Sinha. All rights reserved. Sūci UI. Proprietary: see LICENSE.
"""S18: under the server's demo mark the console shows "Demo data" on every page, signed in or out, the sign-in page lists the demo people
and their roles (never a password), and an export says so in a header and its file name; without the mark none of it is there."""
import re

import pytest

from app.routes.exports import demo_names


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


def test_the_tour_links_every_stop_to_a_screen_that_exists(server, signed_in):
    server.demo = True
    r = signed_in("root").get("/tour")
    hrefs = re.findall(r'<a href="([^"]+)">Open the screen</a>', r.text)
    assert hrefs[5:10] == ["/governance/walls", "/stacks", "/governance/break-glass", "/governance/holds", "/governance/privacy"]
    s = signed_in("root")
    for href in hrefs:
        assert s.get(href).status_code == 200, href


@pytest.mark.parametrize("given, marked", [
    ("attachment; filename=policy.md", "attachment; filename=demo-data-policy.md"),
    ('attachment; filename="a; b.md"', 'attachment; filename="demo-data-a; b.md"'),
    ("attachment; filename*=UTF-8''%C3%A9.md", "attachment; filename*=UTF-8''demo-data-%C3%A9.md"),
    ('attachment; filename="=?UTF-8?Q?=C3=A9.md?="; filename*=UTF-8\'\'%C3%A9.md',
     'attachment; filename="=?UTF-8?Q?demo-data-=C3=A9.md?="; filename*=UTF-8\'\'demo-data-%C3%A9.md'),
    ("attachment", 'attachment; filename="demo-data-export"'),
    ('attachment; filename="demo-data-x.md"', 'attachment; filename="demo-data-x.md"'),
])
def test_demo_file_names_are_prefixed(given, marked):
    assert demo_names(given) == marked


@pytest.mark.parametrize("path, user, name", [("/editions/c2/content", "priya", "policy.md"),
                                               ("/governance/certificates/cert-1?download=1", "root", "certificate.json")])
def test_downloads_are_marked_only_under_the_mark_and_their_bytes_never_change(server, signed_in, path, user, name):
    s = signed_in(user)
    plain = s.get(path)
    assert plain.status_code == 200 and "demo-data" not in plain.headers["content-disposition"] and "x-suci-data" not in plain.headers
    server.demo = True
    marked = s.get(path)
    assert marked.headers["content-disposition"].replace('"', "").endswith("filename=demo-data-" + name)
    assert marked.headers["x-suci-data"] == "Demo data" and marked.content == plain.content
