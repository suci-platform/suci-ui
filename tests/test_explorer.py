# Copyright (c) 2026 Ashutosh Sinha. All rights reserved. Sūci UI. Proprietary: see LICENSE.
"""The WebGL explorer: the console proxies the server's two endpoints and the page only frames them; nothing is fetched from a CDN, the
libraries are vendored with their licences, and the colours come from the console's theme variables."""
import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
STATIC = ROOT / "app" / "web" / "static"
EX = "https://example.org/"


def test_the_explorer_needs_a_sign_in_and_its_feeds_answer_401_as_json(c):
    r = c.get("/graph/explore?iri=" + EX + "n1", follow_redirects=False)
    assert r.status_code == 303 and r.headers["location"].startswith("/login?next=")
    for path in ("/graph/explore/data?iri=x", "/graph/explore/expand?iri=x&group=untyped"):
        r = c.get(path, follow_redirects=False)
        assert r.status_code == 401 and "Sign in" in r.json()["detail"]


def test_the_page_frames_the_picture_with_vendored_scripts_only(signed_in):
    t = signed_in("root").get("/graph/explore", params={"iri": EX + "n1", "hops": "2"}).text
    assert 'id="explorer"' in t and 'data-feed="/graph/explore/data"' in t and 'data-hops="2"' in t
    srcs = re.findall(r'<script[^>]+src="([^"]+)"', t)
    assert "/static/vendor/sigma/sigma.min.js" in srcs and "/static/vendor/graphology/graphology.umd.min.js" in srcs
    assert all(s.startswith("/static/") for s in srcs), srcs
    assert "http://" not in t.split("<main")[1] and "cdn" not in t.lower()


def test_without_an_iri_the_page_is_only_the_form(signed_in):
    t = signed_in("root").get("/graph/explore").text
    assert 'name="iri"' in t and 'id="explorer"' not in t and "sigma" not in t


def test_the_feed_passes_the_servers_answer_on_unchanged(server, signed_in):
    s = signed_in("root")
    r = s.get("/graph/explore/data", params={"iri": EX + "n1", "hops": "2", "limit": "50", "junk": "x"})
    assert r.status_code == 200 and r.headers["cache-control"] == "no-store"
    body = r.json()
    assert [n["iri"] for n in body["nodes"]][0] == EX + "n1" and len(body["edges"]) == 2 and body["groups"] == []
    path, q = server.explore_calls[-1]
    assert path == "/api/v1/graph/neighbourhood" and q == {"iri": EX + "n1", "hops": "2", "limit": "50"}      # nothing else is forwarded


def test_a_hidden_node_and_a_missing_one_are_the_same_404(signed_in):
    s = signed_in("root")
    a = s.get("/graph/explore/data", params={"iri": "urn:test:hidden"})
    b = s.get("/graph/explore/data", params={"iri": "urn:test:nothing"})
    assert a.status_code == b.status_code == 404
    assert a.json()["detail"].replace("hidden", "X") == b.json()["detail"].replace("nothing", "X") == "there is no node urn:test:X"
    assert s.get("/graph/explore/expand", params={"iri": "urn:test:hidden", "group": "untyped"}).status_code == 404


def test_the_servers_one_sentence_errors_reach_the_script(signed_in):
    s = signed_in("root")
    r = s.get("/graph/explore/data", params={"iri": EX + "n1", "hops": "9"})
    assert r.status_code == 400 and r.json()["detail"] == "hops is between 1 and 3."
    r = s.get("/graph/explore/expand", params={"iri": EX + "crowd", "group": "bad"})
    assert r.status_code == 404 and "there is no group bad" in r.json()["detail"]


def test_a_crowded_node_comes_as_groups_and_a_group_opens_a_page_at_a_time(server, signed_in):
    s = signed_in("root")
    n = s.get("/graph/explore/data", params={"iri": EX + "crowd"}).json()
    assert len(n["nodes"]) == 1 and n["groups"][0]["count"] == 250
    first = s.get("/graph/explore/expand", params={"iri": EX + "crowd", "group": "t:QQ", "limit": "200"}).json()
    assert len(first["nodes"]) == 200 and first["next"] == "o:200"
    second = s.get("/graph/explore/expand", params={"iri": EX + "crowd", "group": "t:QQ", "cursor": first["next"], "limit": "200"}).json()
    assert len(second["nodes"]) == 50 and second["next"] is None
    assert server.explore_calls[-1][1]["cursor"] == "o:200"


def test_the_node_and_graph_pages_link_to_the_explorer(signed_in):
    s = signed_in("root")
    assert "/graph/explore" in s.get("/graph").text
    assert "/graph/explore?iri=" in s.get("/graph/node", params={"iri": EX + "n1"}).text


# ------------------------------------------------------------------------------------------------------------------------ vendoring
VENDORED = {"sigma": ("3.0.3", "sigma/sigma.min.js"), "graphology": ("0.26.0", "graphology/graphology.umd.min.js"),
            "graphology-layout-forceatlas2": ("0.10.1", "forceatlas2/webworker.js")}


def test_every_vendored_library_is_there_with_its_own_mit_licence_and_in_the_notice(c):
    notice = (ROOT / "NOTICE").read_text(encoding="utf-8")
    for name, (version, file) in VENDORED.items():
        folder = (STATIC / "vendor" / file).parent
        assert (STATIC / "vendor" / file).stat().st_size > 1000
        lic = (folder / "LICENSE.txt").read_text(encoding="utf-8")
        assert "Permission is hereby granted, free of charge" in lic and "THE SOFTWARE IS PROVIDED \"AS IS\"" in lic
        assert re.search(rf"{re.escape(name)} {re.escape(version)}\b.*MIT", notice), name
        assert c.get("/static/vendor/" + file).status_code == 200


def test_nothing_is_fetched_from_elsewhere():
    for f in list((STATIC / "js").glob("suci_explorer*.js")) + [ROOT / "app/web/templates/explorer.html"]:
        text = f.read_text(encoding="utf-8")
        assert not re.search(r"https?://(?!www\.w3\.org)", text.replace("https://example.org/", "")), f
    for f in (STATIC / "vendor").rglob("*.js"):
        assert "sourceMappingURL" not in f.read_text(encoding="utf-8"), f


def test_the_explorer_is_drawn_with_the_themes_variables_not_colours_of_its_own():
    js = (STATIC / "js" / "suci_explorer.js").read_text(encoding="utf-8")
    assert not re.search(r"#[0-9a-fA-F]{3,8}\b", re.sub(r"'#000'", "", js)), "a colour literal"
    used = set(re.findall(r"--d-[a-z0-9-]+", js))
    themes = (STATIC / "themes" / "suci-themes.css").read_text(encoding="utf-8")
    assert used and all(v + ":" in themes for v in used), used - {v for v in used if v + ":" in themes}
    css = (STATIC / "css" / "suci.css").read_text(encoding="utf-8").split("/* -----", 1)[0] and (STATIC / "css" / "suci.css").read_text(encoding="utf-8")
    block = css[css.index(".explorer-wrap"):]
    assert not re.search(r"#[0-9a-fA-F]{3,8}\b", block)


def test_the_layout_runs_in_a_worker_that_loads_the_vendored_forceatlas2():
    w = (STATIC / "js" / "suci_explorer_layout.worker.js").read_text(encoding="utf-8")
    assert "importScripts('/static/vendor/forceatlas2/webworker.js')" in w
    assert "new Worker(" in (STATIC / "js" / "suci_explorer.js").read_text(encoding="utf-8")
