# Copyright (c) 2026 Ashutosh Sinha. All rights reserved. Sūci UI. Proprietary: see LICENSE.
"""Search models, embedding policies and the search status page: thin forms over the server, refusals in its sentence, hidden nodes as 404."""
from tests.test_admin import csrf_of

MODELS, POLICIES = "/admin/search/models", "/admin/embed-policies"


def token(s):
    return csrf_of(s.get(MODELS).text)


def test_the_pages_need_a_sign_in_and_the_role(c, signed_in):
    for path in (MODELS, POLICIES, "/status"):
        r = c.get(path, follow_redirects=False)
        assert r.status_code == 303 and r.headers["location"].startswith("/login?next=")
    assert signed_in("priya").get(MODELS).status_code == 403


def test_the_list_shows_coverage_and_escapes(signed_in):
    t = signed_in("root").get(MODELS).text
    assert "e5-small" in t and "in use" in t and "50%" in t and "4 of 8 passages" in t and "gw.bank.example" in t
    assert "big<b>" not in t and "big&lt;b&gt;" in t
    assert "query text will be sent to" in t
    assert t.count("Propose switch") == 1 and t.count("Drop vectors") == 1


def test_propose_a_file_and_a_hosted_model(server, signed_in):
    s = signed_in("root")
    tok = token(s)
    r = s.post(MODELS, data={"modelId": "m", "kind": "file", "sha256": "c" * 64, "dimensions": "768", "licence": "MIT", "csrf": tok}, follow_redirects=False)
    assert r.status_code == 303 and "change=chg-add" in r.headers["location"]
    assert server.embed_calls[-1]["body"] == {"modelId": "m", "kind": "file", "sha256": "c" * 64, "dimensions": 768, "licence": "MIT"}
    s.post(MODELS, data={"modelId": "h", "kind": "hosted", "identity": '{"provider": "openai"}', "csrf": tok})
    assert server.embed_calls[-1]["body"] == {"modelId": "h", "kind": "hosted", "identity": {"provider": "openai"}}
    r = s.post(MODELS, data={"modelId": "h", "kind": "hosted", "identity": "{bad", "csrf": tok})
    assert r.status_code == 400 and "identity as a JSON object" in r.text and "{bad" in r.text and len(server.embed_calls) == 2


def test_switch_shows_the_servers_sentence(signed_in):
    s = signed_in("root")
    r = s.post(MODELS + "/use", data={"modelId": "big", "csrf": token(s)})
    assert r.status_code == 409 and "Only 50% of the passages have its vector." in r.text
    r = s.post(MODELS + "/use", data={"modelId": "other", "csrf": token(s)}, follow_redirects=False)
    assert "change=chg-use" in r.headers["location"]


def test_drop_confirms_first(server, signed_in):
    s = signed_in("root")
    tok = token(s)
    assert "confirm" in s.post(MODELS + "/drop-confirm", data={"modelId": "old", "csrf": tok}).text and not server.embed_calls
    t = s.post(MODELS + "/drop", data={"modelId": "old", "csrf": tok}).text
    assert "Dropped 7 vectors of old." in t and "More remain" in t


def test_posts_need_the_token(server, signed_in):
    s = signed_in("root")
    for path, data in ((MODELS, {}), (MODELS + "/use", {"modelId": "m"}), (MODELS + "/drop", {"modelId": "m"}),
                       (POLICIES, {"node": "o=Bank", "maxResidency": "external"})):
        assert s.post(path, data=data).status_code == 403
    assert not server.embed_calls


def test_a_policy_widens_by_proposal_and_narrows_at_once(server, signed_in):
    s = signed_in("root")
    t = s.get(POLICIES, params={"under": "o=Bank"}).text
    assert "sealed stays local" in t and "above" in t
    tok = csrf_of(t)
    r = s.post(POLICIES, data={"node": "o=Bank", "maxResidency": "external", "locked": "on", "reason": "approved gateway", "csrf": tok}, follow_redirects=False)
    assert "done=proposed" in r.headers["location"] and "change=chg-policy" in r.headers["location"]
    assert server.embed_calls[-1]["body"] == {"node": "o=Bank", "maxResidency": "external", "locked": True, "reason": "approved gateway"}
    r = s.post(POLICIES, data={"node": "o=Bank", "maxResidency": "local", "csrf": tok}, follow_redirects=False)
    assert "done=applied" in r.headers["location"]
    assert "applies at once" in s.get(r.headers["location"]).text


def test_a_hidden_node_is_nothing_here(signed_in):
    s = signed_in("root")
    r = s.get(POLICIES, params={"under": "ou=Secret,o=Bank"})
    assert r.status_code == 404 and "Nothing here" in r.text
    r = s.post(POLICIES, data={"node": "ou=Secret,o=Bank", "maxResidency": "local", "csrf": token(s)})
    assert r.status_code == 404 and "Nothing here" in r.text


def test_status_shows_others_only_path_and_residency(server, signed_in):
    server.admin_status = {"mode": "in-server", "state": "ready", "hosted": {"host": "gw.bank.example", "problem": "It did not answer."}, "backlog": 3}
    t = signed_in("priya").get("/status").text
    assert "hosted" in t and "bank-cloud" in t
    assert "gw.bank.example" not in t and "multilingual" not in t and "For administrators" not in t
    assert not any("/search/status" in c for c in server.calls)
    t = signed_in("root").get("/status").text
    assert "gw.bank.example" in t and "It did not answer." in t and "Embed jobs waiting" in t


def test_status_without_the_administrators_route_or_readiness(server, signed_in):
    s = signed_in("root")
    assert "does not report the details" in s.get("/status").text
    server.ready_status = 503
    server.embedder = {"mode": "off", "state": "off"}
    t = s.get("/status").text
    assert ">off<" in t and "local" not in t.split("<h1>")[1].split("</div>")[0]
