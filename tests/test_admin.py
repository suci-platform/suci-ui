# Copyright (c) 2026 Ashutosh Sinha. All rights reserved. Sūci UI. Proprietary: see LICENSE.
"""Admin > Directory, Roles and Audit log: drawn from the server's answers; forms carry a session-bound token; refusals are the server's."""
import re


def csrf_of(html: str) -> str:
    return re.search(r'name="csrf" value="([^"]+)"', html).group(1)


def test_admin_pages_need_a_sign_in(c):
    for path in ("/admin/directory", "/admin/roles", "/admin/audit"):
        r = c.get(path, follow_redirects=False)
        assert r.status_code == 303 and r.headers["location"].startswith("/login?next=%2Fadmin%2F")


def test_the_server_decides_who_administers(signed_in):
    r = signed_in("priya").get("/admin/roles?at=o=Bank")
    assert r.status_code == 403 and "a role you do not hold here" in r.text and "role.assign" in r.text


def test_the_directory_shows_what_a_node_holds_never_what_it_says(signed_in):
    r = signed_in("root").get("/admin/directory", params={"under": "ou=Risk,o=Bank"})
    assert r.status_code == 200
    assert "Never what a document says" in r.text and "Credit Policy" in r.text and "encrypted" in r.text
    assert "scheduled · visible from 2099-01-01" in r.text, "a window not yet open, shown as such"
    assert 'href="/admin/directory?under=o%3DBank">Bank<' in r.text, "the path back up"


def test_roles_show_who_holds_what_here_and_why(signed_in):
    r = signed_in("root").get("/admin/roles", params={"at": "ou=Risk,o=Bank"})
    assert r.status_code == 200
    assert "Held here · 1" in r.text and "Inherited from above · 1" in r.text and "Waiting for a second person · 1" in r.text
    assert "System Administrator" not in r.text.split("Grant a role")[1].split("</form>")[0], "platform roles only for role.manage"
    assert ">Approve</button>" in r.text, "root may approve nina's request for herself"
    assert r.text.count(">End</button>") == 1, "an inherited role is ended where it was granted"


def test_granting_posts_to_the_server_with_a_token(server, signed_in):
    s = signed_in("root")
    token = csrf_of(s.get("/admin/roles?at=ou=Risk,o=Bank").text)
    r = s.post("/admin/roles/grant", data={"principal": "ted", "role": "reader", "scope": "ou=Risk,o=Bank", "reason": "new joiner",
                                           "at": "ou=Risk,o=Bank", "csrf": token}, follow_redirects=False)
    assert r.status_code == 303 and r.headers["location"] == "/admin/roles?done=granted&at=ou%3DRisk%2Co%3DBank"
    assert server.granted[-1] == {"principal": "ted", "role": "reader", "scope": "ou=Risk,o=Bank", "reason": "new joiner"}
    assert "Role granted." in s.get(r.headers["location"]).text


def test_a_role_for_yourself_becomes_a_request(signed_in):
    s = signed_in("root")
    token = csrf_of(s.get("/admin/roles?at=o=Bank").text)
    r = s.post("/admin/roles/grant", data={"principal": "root", "role": "reader", "scope": "o=Bank", "at": "o=Bank", "csrf": token}, follow_redirects=False)
    assert "done=proposed" in r.headers["location"]


def test_a_refusal_is_shown_and_the_form_kept(signed_in):
    s = signed_in("root")
    token = csrf_of(s.get("/admin/roles?at=o=Bank").text)
    r = s.post("/admin/roles/grant", data={"principal": "ted", "role": "system-admin", "reason": "please", "at": "o=Bank", "csrf": token})
    assert r.status_code == 403 and "role.manage over the installation" in r.text and 'value="please"' in r.text


def test_a_form_without_its_token_is_refused(server, signed_in):
    s = signed_in("root")
    r = s.post("/admin/roles/assignments/a-1/end", data={"csrf": "forged"})
    assert r.status_code == 403 and "form has expired" in r.text and server.ended == []
    token = csrf_of(s.get("/admin/roles").text)
    assert s.post("/admin/roles/assignments/a-1/end", data={"csrf": token}, follow_redirects=False).status_code == 303 and server.ended == ["a-1"]


def test_the_audit_log_flags_privileged_reads(signed_in):
    s = signed_in("root")
    r = s.get("/admin/audit")
    assert r.status_code == 200 and 'class="row-priv"' in r.text and "Privileged reads · 1" in r.text and "priya" in r.text
    only = s.get("/admin/audit?privileged=true&days=30")
    assert "priya" not in only.text.split("<tbody>")[1] and "sys" in only.text
