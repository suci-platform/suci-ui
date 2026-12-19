# Copyright (c) 2026 Ashutosh Sinha. All rights reserved. Sūci UI. Proprietary: see LICENSE.
"""People and groups, keys, and the Cluster page."""
from tests.test_admin import csrf_of


def test_people_are_listed_found_and_added(server, signed_in):
    s = signed_in("root")
    r = s.get("/admin/people")
    assert r.status_code == 200 and "risk-bot" in r.text and "risk-team" in r.text
    agents = s.get("/admin/people", params={"kind": "AGENT"}).text
    assert 'href="/admin/people/risk-bot"' in agents and 'href="/admin/people/ted"' not in agents
    r = s.post("/admin/people", data={"principal": "ledger-bot", "kind": "AGENT", "name": "Ledger assistant", "library": "o=Bank", "csrf": csrf_of(r.text)},
               follow_redirects=False)
    assert r.status_code == 303 and r.headers["location"] == "/admin/people/ledger-bot?done=added"
    again = s.post("/admin/people", data={"principal": "ledger-bot", "kind": "AGENT", "name": "Again", "csrf": csrf_of(s.get("/admin/people").text)})
    assert again.status_code == 409 and "already" in again.text and 'value="Again"' in again.text, "refused, the form kept"
    assert signed_in("priya").get("/admin/people").status_code == 403


def test_an_agent_key_is_shown_once_and_can_be_revoked(server, signed_in):
    s = signed_in("root")
    page = s.get("/admin/people/risk-bot")
    assert "Issue a key" in page.text and "Library Card" in page.text
    r = s.post("/admin/people/risk-bot/keys", data={"label": "production", "days": "30", "csrf": csrf_of(page.text)})
    assert r.status_code == 201 and "shown this once" in r.text and "suci_ak_0000000000000000_" in r.text
    assert r.headers["cache-control"] == "no-store", "the page with the secret is never cached"
    later = s.get("/admin/people/risk-bot")
    assert "suci_ak_0000000000000000_" not in later.text and "ak_0000000000000000" in later.text, "listed after, never shown again"
    r = s.post("/admin/people/risk-bot/keys/ak_0000000000000000/revoke", data={"csrf": csrf_of(later.text)}, follow_redirects=False)
    assert r.status_code == 303 and "revoked" in s.get(r.headers["location"]).text


def test_groups_deactivation_and_a_persons_own_keys(server, signed_in):
    s = signed_in("root")
    g = s.get("/admin/people/risk-team")
    assert "Members · 1" in g.text
    s.post("/admin/people/risk-team/members", data={"member": "risk-bot", "csrf": csrf_of(g.text)})
    assert server.members["risk-team"] == ["ted", "risk-bot"]
    ted = s.get("/admin/people/ted")
    assert "writer" in ted.text and "risk-team" in ted.text and "Issue a key" not in ted.text, "keys go to agents; people issue their own"
    s.post("/admin/people/ted/deactivate", data={"csrf": csrf_of(ted.text)})
    assert server.people_db["ted"]["active"] is False
    p = signed_in("priya")
    mine = p.get("/account/keys")
    assert mine.status_code == 200 and "No key." in mine.text
    r = p.post("/account/keys", data={"label": "laptop", "days": "7", "csrf": csrf_of(mine.text)})
    assert r.status_code == 201 and "suci_ak_" in r.text
    assert "laptop" in p.get("/account/keys").text and "Manage my keys" in p.get("/account").text


def test_the_cluster_page_is_for_operators(signed_in):
    assert signed_in("priya").get("/admin/cluster").status_code == 403
