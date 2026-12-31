# Copyright (c) 2026 Ashutosh Sinha. All rights reserved. Sūci UI. Proprietary: see LICENSE.
"""My account, and every page the menus name that is not built yet: the server marks those `planned` with the sprint that builds them,
so opening one explains what it will do instead of failing. Anything else is a proper "not found" page. Registered last."""
from __future__ import annotations

from fastapi import APIRouter, Request
from fastapi.responses import HTMLResponse, RedirectResponse

from app.core.backend import BackendError
from app.routes.common import ident, page

router = APIRouter()


@router.get("/account", response_class=HTMLResponse)
def account(request: Request):
    who = ident(request)
    if who is None:
        return RedirectResponse("/login?next=/account", status_code=303)
    try:
        me = request.app.state.backend.me(who)
    except BackendError:
        me = {"username": who.user, "displayName": who.display, "roles": list(who.roles), "powers": list(who.powers)}
    return page(request, "account.html", who, me=me, powers=sorted(p for p in me.get("powers", []) if p != "*"),
                every=("*" in me.get("powers", [])))


# S18 §6: the tour's twelve stops, each linked to its screen. The page holds no data of its own: every stop's screen shows only what the person
# signed in may reach, and each stop is a test (docs/TOUR.md in suci-server; PilotTourServerTest; pilot check).
TOUR = [
    ("Priya", "searches and opens the Reading Room: an answer with quotes, each one opening its passage", "/rooms"),
    ("Priya", "moves Time Machine back: the answer of then, from the Editions of then that she may still read", "/time-machine"),
    ("Marc", "publishes Market Risk Limits Policy @5 through the review step; Aisha approves", "/dock"),
    ("Marc", "opens the diff @4 to @5: numbers first, VaR EUR 12m to 10m", "/stacks"),
    ("Marc and Aisha", "each get a task for a limit sheet whose table restates EUR 12m; Priya gets a notice on her earlier answer. A limit "
     "restated only in prose makes no task (LIMITS)", "/tasks"),
    ("Elena", "opens a wall around Market Risk; Priya loses the policy and cannot tell why", "/governance/walls"),
    ("Daniel", "opens the new Edition of the limits policy from the Stacks, then its ripple run: the withheld count the publisher never sees, "
     "the boundary rule", "/stacks"),
    ("Elena", "asks for break-glass; Daniel's second approves; Daniel reviews what she read", "/governance/break-glass"),
    ("Daniel, Nadia, Karl and Omar", "hold a note made for this stop; ask to destroy it; release; destroy; verify the certificate. A held "
     "Edition cannot be destroyed; released, it goes and the certificate verifies", "/governance/holds"),
    ("Nadia", "opens a DSAR case for “Head of Market Risk” (a second person approves it): the places found, each without words she may not "
     "read", "/governance/privacy"),
    ("Vera", "opens the model cards and the signed exam reports", "/library-exam"),
    ("Priya's agent", "searches as the agent and tries the Reading Room: a part of what Priya finds, never more; the Reading Room refuses agents",
     "/rooms"),
]


@router.get("/tour", response_class=HTMLResponse)
def tour(request: Request):
    """Only under the demo mark (the server puts /tour in the menus then); otherwise the plain "not found" page."""
    who = ident(request)
    if who is None:
        return RedirectResponse("/login?next=/tour", status_code=303)
    try:
        shell = request.app.state.backend.shell(who) or {}
    except BackendError:
        shell = {}
    if not shell.get("demo"):
        return page(request, "not_found.html", who, status_code=404, href="/tour")
    return page(request, "tour.html", who, stops=[{"n": i + 1, "who": w, "what": t, "href": h} for i, (w, t, h) in enumerate(TOUR)])


def _entry(shell_menus: list, tiles: list, href: str) -> dict | None:
    for m in shell_menus:
        for it in m.get("items", []):
            if not it.get("separator") and it.get("href") == href:
                return {"label": it.get("label"), "note": it.get("note"), "icon": it.get("icon"), "planned": it.get("planned"), "menu": m.get("label")}
    for t in tiles:
        if t.get("href") == href:
            return {"label": t.get("title"), "note": t.get("text"), "icon": t.get("icon"), "planned": t.get("planned"), "menu": None}
    return None


@router.get("/{path:path}", response_class=HTMLResponse, include_in_schema=False)
def anything_else(request: Request, path: str):
    who = ident(request)
    href = "/" + path.rstrip("/")
    if who is None:
        return RedirectResponse(f"/login?next={href}", status_code=303) if href.startswith(("/admin", "/stacks", "/dock")) else \
            page(request, "not_found.html", None, status_code=404, href=href)
    try:
        shell = request.app.state.backend.shell(who)
    except BackendError:
        shell = {}
    entry = _entry(shell.get("menus", []), shell.get("tiles", []), href)
    if entry and entry.get("planned"):
        return page(request, "planned.html", who, entry=entry, href=href, sprint=entry["planned"].lstrip("S"))
    return page(request, "not_found.html", who, status_code=404, href=href)
