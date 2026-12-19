# Copyright (c) 2026 Ashutosh Sinha. All rights reserved. Sūci UI. Proprietary: see LICENSE.
"""Graph: results drawn from the server's W3C JSON, always escaped, IRIs linked; the server's one-sentence errors shown as they are."""
from tests.test_admin import csrf_of

EX = "https://example.org/"


def run(s, query="SELECT ?s ?label WHERE { ?s ?p ?label }", **kw):
    token = csrf_of(s.get("/graph").text)
    return s.post("/graph", data={"query": query, "csrf": token, **kw})


def test_graph_pages_need_a_sign_in(c):
    for path in ("/graph", "/graph/node?iri=x", "/graph/kgs"):
        r = c.get(path, follow_redirects=False)
        assert r.status_code == 303 and r.headers["location"].startswith("/login?next=")


def test_results_are_escaped_and_iris_are_links(signed_in):
    t = run(signed_in("root")).text
    assert "<script>alert(1)</script>" not in t and "&lt;script&gt;alert(1)&lt;/script&gt;" in t
    assert f'href="/graph/node?iri={EX.replace(":", "%3A").replace("/", "%2F")}n1"' in t and "5 rows" in t
    assert "@en" in t and "XMLSchema#integer" in t and "elapsed" not in t.lower()


def test_the_form_sends_what_was_chosen(server, signed_in):
    run(signed_in("root"), under="o=Bank", graphs="all", limit="3", validAt="2027-01-01T00:00:00Z")
    assert server.graph_calls[-1] == {"query": "SELECT ?s ?label WHERE { ?s ?p ?label }", "graphs": "all", "limit": 3, "under": "o=Bank",
                                      "validAt": "2027-01-01T00:00:00Z"}


def test_ask_is_yes_or_no(signed_in):
    s = signed_in("root")
    assert "Result: yes" in run(s, "ASK { ?a ?b ?c }").text
    assert "Result: no" in run(s, "ASK { NONE }").text


def test_truncated_is_a_plain_note(signed_in):
    t = run(signed_in("root"), limit="2").text
    assert "cut short" in t and "row limit" in t and "2 rows" in t
    assert "cut short" not in run(signed_in("root")).text


def test_each_error_kind_shows_the_servers_sentence(signed_in):
    s = signed_in("root")
    r = run(s, "BAD")
    assert r.status_code == 400 and "does not parse: line 1, column 5" in r.text
    r = run(s, "SELECT * WHERE { MINUS }")
    assert r.status_code == 400 and "not supported: MINUS" in r.text
    r = run(s, "BOOM")
    assert r.status_code == 500 and "the query failed; ask an administrator" in r.text and "q-77" in r.text
    r = run(s, "SELECT * {}", under="cn=Nope,o=Bank")
    assert r.status_code == 404 and "there is no node cn=Nope,o=Bank" in r.text
    r = run(s, "BUSY")
    assert r.status_code == 429 and "you already have 2 queries running" in r.text


def test_an_empty_or_oversized_query_is_stopped_in_the_console(server, signed_in):
    s = signed_in("root")
    assert run(s, "  ").status_code == 400
    assert run(s, "SELECT " + "x" * (33 * 1024)).status_code == 413
    assert run(s, limit="many").status_code == 400
    assert not server.graph_calls


def test_out_of_bounds_values_show_the_servers_sentence(signed_in):
    s = signed_in("root")
    r = run(s, graphs="nonsense")
    assert r.status_code == 400 and "graphs must be editions, domain or all" in r.text
    r = run(s, limit="99999")
    assert r.status_code == 400 and "limit must be between 1 and 10000" in r.text
    r = run(s, limit="0")
    assert r.status_code == 400 and "limit must be between 1 and 10000" in r.text

def test_a_forged_form_is_refused(server, signed_in):
    r = signed_in("root").post("/graph", data={"query": "ASK {}", "csrf": "forged"})
    assert r.status_code == 403 and "expired" in r.text and not server.graph_calls


def test_examples_fill_the_editor(signed_in):
    t = signed_in("root").get("/graph", params={"q": "ASK { ?a ?b ?c }"}).text
    assert "Examples" in t and ">ASK { ?a ?b ?c }</textarea>" in t


def test_node_page_pages_and_escapes(signed_in):
    s = signed_in("root")
    t = s.get("/graph/node", params={"iri": EX + "n1"}).text
    assert "Node &lt;1&gt;" in t and f"{EX}Thing" in t and f"{EX}n2" in t and "&lt;b&gt;hi&lt;/b&gt;" in t and "<b>hi</b>" not in t
    assert f"{EX}cites" not in t and "cursor=2" in t
    t = s.get("/graph/node", params={"iri": EX + "n1", "cursor": "2"}).text
    assert f"{EX}cites" in t and "cursor=" not in t and f"/graph/node?iri=https%3A%2F%2Fexample.org%2Fn3" in t


def test_an_unknown_node_is_refused_with_the_servers_words(signed_in):
    r = signed_in("root").get("/graph/node", params={"iri": "urn:nope"})
    assert r.status_code == 404 and "there is no node urn:nope" in r.text


def test_kgs_list(signed_in):
    t = signed_in("root").get("/graph/kgs").text
    assert "Risk domain" in t and "urn:kg:domain/risk" in t and "ou=Risk,o=Bank" in t and "https://onto.example/risk" in t


def test_depth_truncation_has_its_own_words(signed_in):
    t = run(signed_in("root"), "SELECT * WHERE { ?a <p>+ ?b } # DEEP").text
    assert "path depth limit of 8 steps" in t and "raise the limit" not in t


def test_examples_are_accepted_by_the_server_grammar(signed_in):
    from app.routes.graph_routes import EXAMPLES
    t = " ".join(x["text"] for x in EXAMPLES)
    assert "GROUP BY" not in t and "COUNT" not in t and "suci.example" not in t and "urn:suci:vocab:Mention" in t


def test_kgs_truncated_is_one_line(server, signed_in):
    assert "list is cut short" not in signed_in("root").get("/graph/kgs").text
    server.kgs_truncated = True
    assert "The list is cut short." in signed_in("root").get("/graph/kgs").text
