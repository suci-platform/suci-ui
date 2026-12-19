# Copyright (c) 2026 Ashutosh Sinha. All rights reserved. Sūci UI. Proprietary: see LICENSE.
"""Ontologies: drawn from the server's answers; Publish and Bind appear only when the server said so; a change shows the server's preview first."""
import json

from tests.test_admin import csrf_of

V1, V2 = "https://onto.example/risk/1.0.0", "https://onto.example/risk/2.0.0"
RISK = "https://onto.example/risk"
VOL = "cn=Credit Policy,ou=Risk,o=Bank"
WING = "ou=Risk,o=Bank"


def bundle(iri="https://onto.example/risk/3.0.0", owl="# three"):
    return json.dumps({"format": "suci-ontology-bundle/1", "versionIri": iri, "version": "3.0.0", "owl": owl}).encode()


def test_ontology_pages_need_a_sign_in(c):
    for path in ("/ontologies", "/ontologies/edition?versionIri=x", "/ontologies/bindings"):
        r = c.get(path, follow_redirects=False)
        assert r.status_code == 303 and r.headers["location"].startswith("/login?next=")


def test_the_list_shows_ontologies_and_editions_newest_first(signed_in):
    t = signed_in("priya").get("/ontologies").text
    assert "Risk ontology" in t and RISK in t and t.index("2.0.0") < t.index("1.0.0")
    assert "Publish an Edition" not in t and "needs the ontology.publish power" in t, "a reader is not offered Publish"
    assert "Publish an Edition" in signed_in("root").get("/ontologies").text


def test_publishing_redirects_to_the_new_edition(server, signed_in):
    s = signed_in("root")
    r = s.post("/ontologies/publish", data={"csrf": csrf_of(s.get("/ontologies").text)}, files={"file": ("bundle.json", bundle(), "application/json")},
               follow_redirects=False)
    assert r.status_code == 303 and r.headers["location"].startswith("/ontologies/edition?versionIri=")
    assert server.onto_calls[-1]["body"] == bundle() and server.onto_calls[-1]["type"] == "application/json"
    assert "3.0.0" in s.get(r.headers["location"]).text


def test_a_conflict_a_bad_bundle_and_a_refusal_show_the_servers_sentence(signed_in):
    s = signed_in("root")
    token = csrf_of(s.get("/ontologies").text)
    f = lambda b: {"file": ("bundle.json", b, "application/json")}
    r = s.post("/ontologies/publish", data={"csrf": token}, files=f(bundle(V1, "# other")))
    assert r.status_code == 409 and "published already with different content" in r.text
    r = s.post("/ontologies/publish", data={"csrf": token}, files=f(b"not json"))
    assert r.status_code == 400 and "versionIri is missing" in r.text
    assert s.post("/ontologies/publish", data={"csrf": token}, files=f(b"")).status_code == 400
    assert s.post("/ontologies/publish", data={"csrf": "forged"}, files=f(bundle())).status_code == 403
    p = signed_in("priya")
    r = p.post("/ontologies/publish", data={"csrf": csrf_of(p.get("/account/keys").text)}, files=f(bundle()))
    assert r.status_code == 403 and "ontology.publish" in r.text


def test_a_bundle_over_8_mib_is_stopped_before_it_is_sent(server, signed_in):
    s = signed_in("root")
    big = b" " * (8 * 1024 * 1024 + 1)
    r = s.post("/ontologies/publish", data={"csrf": csrf_of(s.get("/ontologies").text)}, files={"file": ("b.json", big, "application/json")})
    assert r.status_code == 413 and "8 MiB" in r.text and not server.onto_calls


def test_the_same_bytes_again_open_the_existing_edition(server, signed_in):
    s = signed_in("root")
    token = csrf_of(s.get("/ontologies").text)
    same = {"file": ("bundle.json", bundle(V1, "# risk 1.0.0\n<x> rdfs:label \"<script>alert(1)</script>\" ."), "application/json")}
    r = s.post("/ontologies/publish", data={"csrf": token}, files=same, follow_redirects=False)
    assert r.status_code == 303 and V1.replace(":", "%3A").replace("/", "%2F") in r.headers["location"]


def test_an_edition_page_escapes_the_turtle(signed_in):
    t = signed_in("priya").get("/ontologies/edition", params={"versionIri": V1}).text
    assert "<script>alert(1)</script>" not in t and "&lt;script&gt;alert(1)&lt;/script&gt;" in t
    assert "ML-DSA-65" in t and "Ed25519" in t and "verified" in t and "b" * 64 in t and "<pre" in t
    assert signed_in("priya").get("/ontologies/edition", params={"versionIri": "nope"}).status_code == 404


def test_bindings_show_direct_inherited_and_effective_with_where_from(signed_in):
    s = signed_in("priya")
    t = s.get("/ontologies/bindings", params={"at": WING}).text
    assert "Inherited from above" in t and "From" in t and "o=Bank" in t and V1 in t
    assert "Unbind" not in t and "Bind an Edition here" not in t, "no buttons without you.bind"
    assert "Binding here needs" in t


def test_the_nearest_binding_wins_and_a_node_can_pin_another_version(server, signed_in):
    server.bind_at(WING, RISK, V2)
    t = signed_in("root").get("/ontologies/bindings", params={"at": VOL}).text
    eff = t.split("Effective here")[1].split("Bound directly")[0]
    assert V2 in eff and V1 not in eff and "ou=Risk,o=Bank" in eff


def test_choosing_a_node_by_browsing(signed_in):
    s = signed_in("root")
    t = s.get("/ontologies/bindings").text
    assert "o=Bank" in t and "Show bindings" in t
    deeper = s.get("/ontologies/bindings", params={"under": "o=Bank"}).text
    assert "Risk" in deeper and "Show bindings on Bank" in deeper


def test_a_bind_shows_the_preview_first_and_confirm_performs_it(server, signed_in):
    s = signed_in("root")
    page = s.get("/ontologies/bindings", params={"at": WING}).text
    assert "Bind an Edition here" in page and "Unbind" not in page.split("Bound directly")[1].split("Inherited")[0].replace("Bound directly on this node", "")
    r = s.post("/ontologies/bindings/preview", data={"at": WING, "action": "BIND", "versionIri": V2, "csrf": csrf_of(page)})
    assert r.status_code == 200 and "Nothing has changed yet" in r.text
    assert V1 in r.text and "ou=Special,o=Bank" in r.text and "Confirm" in r.text and "Cancel" in r.text
    assert not [c for c in server.onto_calls if c["method"] == "PUT"], "the preview changes nothing"
    done = s.post("/ontologies/bindings/confirm", data={"at": WING, "action": "BIND", "ontologyIri": RISK, "versionIri": V2, "csrf": csrf_of(r.text)},
                  follow_redirects=False)
    assert done.status_code == 303 and "done=bound" in done.headers["location"]
    assert server.onto_calls[-1]["method"] == "PUT" and server.onto_calls[-1]["body"]["versionIri"] == V2
    assert V2 in s.get(done.headers["location"]).text


def test_an_unbind_goes_through_preview_and_confirm_too(server, signed_in):
    s = signed_in("root")
    page = s.get("/ontologies/bindings", params={"at": "o=Bank"}).text
    assert "Unbind" in page
    r = s.post("/ontologies/bindings/preview", data={"at": "o=Bank", "action": "UNBIND", "ontologyIri": RISK, "csrf": csrf_of(page)})
    assert "Unbind: check the change" in r.text and "Confirm" in r.text
    done = s.post("/ontologies/bindings/confirm", data={"at": "o=Bank", "action": "UNBIND", "ontologyIri": RISK, "csrf": csrf_of(r.text)},
                  follow_redirects=False)
    assert done.status_code == 303 and server.onto_calls[-1]["method"] == "DELETE" and not server.bindings["o=Bank"]


def test_a_forged_form_or_a_reader_changes_nothing(server, signed_in):
    s = signed_in("root")
    assert s.post("/ontologies/bindings/confirm", data={"at": WING, "action": "BIND", "ontologyIri": RISK, "versionIri": V2, "csrf": "forged"}).status_code == 403
    p = signed_in("priya")
    r = p.post("/ontologies/bindings/preview", data={"at": WING, "action": "UNBIND", "ontologyIri": RISK, "csrf": csrf_of(p.get("/account/keys").text)})
    assert r.status_code == 403 and "ontology.publish" in r.text
    assert not [c for c in server.onto_calls if c["method"] in ("PUT", "DELETE")]


def test_an_unknown_node_is_a_plain_not_found(signed_in):
    r = signed_in("root").get("/ontologies/bindings", params={"at": "ou=Nowhere,o=Bank"})
    assert r.status_code == 404 and "Not found" in r.text
