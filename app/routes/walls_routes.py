# Copyright (c) 2026 Ashutosh Sinha. All rights reserved. Sūci UI. Proprietary: see LICENSE.
"""Walls, insiders, crossings and break-glass (S17 §1, §2, §9). Thin: what tightens the server applies at once, what loosens it only
proposes; who may see a wall, its insiders, a grant or a reason is the server's to say."""
from __future__ import annotations

from urllib.parse import quote

from fastapi import APIRouter, Form, Request

from app.core.backend import BackendError
from app.routes.governance import act, fail, filled, lines, optional, show, view

router = APIRouter(prefix="/governance")


# ----------------------------------------------------------------------------------------------------------------------------------- walls
def _walls(request: Request, who, notice=None, status_code=200):
    try:
        walls = request.app.state.backend.gov(who, "GET", ("walls",))["items"]
    except BackendError as e:
        return fail(request, who, e, "Walls")
    return view(request, who, "walls.html", status_code, notice, walls=walls)


@router.get("/walls")
def walls(request: Request):
    return show(request, "/governance/walls", lambda who: _walls(request, who))


@router.post("/walls")
def open_wall(request: Request, code: str = Form(""), nodes: str = Form(""), reason: str = Form(""), csrf: str = Form("")):
    body = {"code": code.strip(), "nodes": lines(nodes), "reason": reason}
    return act(request, "/governance/walls", csrf, lambda *a: _walls(request, *a), lambda b, who: b.gov(who, "POST", ("walls",), body),
               lambda out: "/governance/walls/" + quote(out["wallId"], safe=""))


# ------------------------------------------------------------------------------------------------------------------------------- crossings
def _crossings(request: Request, who, notice=None, status_code=200):
    b = request.app.state.backend
    try:
        mine = b.gov(who, "GET", ("walls", "crossings", "mine"))["items"]
        unreviewed = optional(lambda: b.gov(who, "GET", ("walls", "crossings", "unreviewed"))["items"])
    except BackendError as e:
        return fail(request, who, e, "Crossings")
    return view(request, who, "crossings.html", status_code, notice, mine=mine, unreviewed=unreviewed,
                wall=request.query_params.get("wall", ""))


@router.get("/walls/crossings")          # before /walls/{wall_id}
def crossings(request: Request):
    return show(request, "/governance/walls/crossings", lambda who: _crossings(request, who))


def _cross(request: Request, csrf, here, render, wall_id, person, length, unit, reason):
    n = int(length) if length.strip().isdigit() else None
    body = filled(person=person, reason=reason, **({unit: n} if unit in ("days", "hours") else {}))
    return act(request, here, csrf, render, lambda b, who: b.gov(who, "POST", ("walls", wall_id, "crossings"), body))


@router.post("/walls/crossings")
def propose_crossing(request: Request, wall: str = Form(""), person: str = Form(""), length: str = Form(""), unit: str = Form("days"),
                     reason: str = Form(""), csrf: str = Form("")):
    return _cross(request, csrf, "/governance/walls/crossings", lambda *a: _crossings(request, *a), wall.strip() or "-", person, length, unit, reason)


@router.get("/walls/crossings/{crossing_id}/reason")
def crossing_reason(request: Request, crossing_id: str):
    def render(who):
        try:
            out = request.app.state.backend.gov(who, "GET", ("walls", "crossings", crossing_id, "reason"))
        except BackendError as e:
            return fail(request, who, e, "Crossings")
        return view(request, who, "sealed_reason.html", reason=out.get("reason"), back="/governance/walls/crossings", back_label="Crossings")
    return show(request, f"/governance/walls/crossings/{quote(crossing_id, safe='')}/reason", render)


@router.post("/walls/crossings/{crossing_id}/end")
def end_crossing(request: Request, crossing_id: str, csrf: str = Form("")):
    return act(request, "/governance/walls/crossings", csrf, lambda *a: _crossings(request, *a),
               lambda b, who: b.gov(who, "POST", ("walls", "crossings", crossing_id, "end")))


@router.post("/walls/crossings/{crossing_id}/review")
def review_crossing(request: Request, crossing_id: str, outcome: str = Form(""), note: str = Form(""), csrf: str = Form("")):
    return act(request, "/governance/walls/crossings", csrf, lambda *a: _crossings(request, *a),
               lambda b, who: b.gov(who, "POST", ("walls", "crossings", crossing_id, "review"), {"outcome": outcome, "note": note}))


# ------------------------------------------------------------------------------------------------------------------------------- one wall
def _wall(request: Request, who, wall_id: str, notice=None, status_code=200):
    b = request.app.state.backend
    try:
        wall = b.gov(who, "GET", ("walls", wall_id))
        insiders = optional(lambda: b.gov(who, "GET", ("walls", wall_id, "insiders"))["items"])
    except BackendError as e:
        return fail(request, who, e, "Wall")
    return view(request, who, "wall.html", status_code, notice, wall=wall, insiders=insiders)


def _wall_path(wall_id: str) -> str:
    return "/governance/walls/" + quote(wall_id, safe="")


def _wall_post(request: Request, wall_id: str, csrf: str, parts: tuple, body: dict | None):
    return act(request, _wall_path(wall_id), csrf, lambda *a: _wall(request, a[0], wall_id, *a[1:]),
               lambda b, who: b.gov(who, "POST", ("walls", wall_id, *parts), body))


@router.get("/walls/{wall_id}")
def wall(request: Request, wall_id: str):
    return show(request, _wall_path(wall_id), lambda who: _wall(request, who, wall_id))


@router.post("/walls/{wall_id}/close")
def close_wall(request: Request, wall_id: str, reason: str = Form(""), csrf: str = Form("")):
    return _wall_post(request, wall_id, csrf, ("close",), {"reason": reason})


@router.post("/walls/{wall_id}/nodes")
def add_node(request: Request, wall_id: str, node: str = Form(""), csrf: str = Form("")):
    return _wall_post(request, wall_id, csrf, ("nodes",), {"node": node.strip()})


@router.post("/walls/{wall_id}/nodes/remove")
def remove_node(request: Request, wall_id: str, node: str = Form(""), reason: str = Form(""), csrf: str = Form("")):
    return _wall_post(request, wall_id, csrf, ("nodes", "remove"), {"node": node.strip(), "reason": reason})


@router.post("/walls/{wall_id}/insiders/first")
def first_insiders(request: Request, wall_id: str, persons: str = Form(""), groups: str = Form(""), reason: str = Form(""),
                   csrf: str = Form("")):
    return _wall_post(request, wall_id, csrf, ("insiders", "first"), {"persons": lines(persons), "groups": lines(groups), "reason": reason})


@router.post("/walls/{wall_id}/insiders")
def add_insider(request: Request, wall_id: str, kind: str = Form("person"), name: str = Form(""), reason: str = Form(""),
                csrf: str = Form("")):
    return _wall_post(request, wall_id, csrf, ("insiders",), {**filled(**{"group" if kind == "group" else "person": name}), "reason": reason})


@router.post("/walls/{wall_id}/insiders/remove")
def remove_insider(request: Request, wall_id: str, kind: str = Form("person"), name: str = Form(""), csrf: str = Form("")):
    return _wall_post(request, wall_id, csrf, ("insiders", "remove"), filled(**{"group" if kind == "group" else "person": name}))


@router.post("/walls/{wall_id}/crossings")
def wall_crossing(request: Request, wall_id: str, person: str = Form(""), length: str = Form(""), unit: str = Form("days"),
                  reason: str = Form(""), csrf: str = Form("")):
    return _cross(request, csrf, _wall_path(wall_id), lambda *a: _wall(request, a[0], wall_id, *a[1:]), wall_id, person, length, unit, reason)


# ----------------------------------------------------------------------------------------------------------------------------- break-glass
def _glass(request: Request, who, notice=None, status_code=200):
    b = request.app.state.backend
    try:
        mine = b.gov(who, "GET", ("break-glass", "mine"))["items"]
        unreviewed = optional(lambda: b.gov(who, "GET", ("break-glass", "unreviewed"))["items"])
    except BackendError as e:
        return fail(request, who, e, "Break-glass")
    return view(request, who, "break_glass.html", status_code, notice, mine=mine, unreviewed=unreviewed)


@router.get("/break-glass")
def break_glass(request: Request):
    return show(request, "/governance/break-glass", lambda who: _glass(request, who))


@router.post("/break-glass")
def request_glass(request: Request, node: str = Form(""), reason: str = Form(""), mode: str = Form("APPROVED"), csrf: str = Form("")):
    return act(request, "/governance/break-glass", csrf, lambda *a: _glass(request, *a),
               lambda b, who: b.gov(who, "POST", ("break-glass",), {"node": node.strip(), "reason": reason, "mode": mode}))


def _grant(request: Request, who, grant_id: str, notice=None, status_code=200):
    try:
        reads = request.app.state.backend.gov(who, "GET", ("break-glass", grant_id, "reads"))["items"]
    except BackendError as e:
        return fail(request, who, e, "Break-glass")
    return view(request, who, "break_glass_grant.html", status_code, notice, grant_id=grant_id, reads=reads)


@router.get("/break-glass/{grant_id}")
def grant(request: Request, grant_id: str):
    return show(request, f"/governance/break-glass/{quote(grant_id, safe='')}", lambda who: _grant(request, who, grant_id))


@router.get("/break-glass/{grant_id}/reason")
def grant_reason(request: Request, grant_id: str):
    """For the approver of a proposed grant (by its change id) and for its reviewer (by its grant id)."""
    def render(who):
        try:
            out = request.app.state.backend.gov(who, "GET", ("break-glass", grant_id, "reason"))
        except BackendError as e:
            return fail(request, who, e, "Break-glass")
        return view(request, who, "sealed_reason.html", reason=out.get("reason"), back="/governance/break-glass", back_label="Break-glass")
    return show(request, f"/governance/break-glass/{quote(grant_id, safe='')}/reason", render)


@router.post("/break-glass/{grant_id}/close")
def close_grant(request: Request, grant_id: str, csrf: str = Form("")):
    return act(request, "/governance/break-glass", csrf, lambda *a: _glass(request, *a),
               lambda b, who: b.gov(who, "POST", ("break-glass", grant_id, "close")))


@router.post("/break-glass/{grant_id}/review")
def review_grant(request: Request, grant_id: str, outcome: str = Form(""), note: str = Form(""), csrf: str = Form("")):
    return act(request, f"/governance/break-glass/{quote(grant_id, safe='')}", csrf, lambda *a: _grant(request, a[0], grant_id, *a[1:]),
               lambda b, who: b.gov(who, "POST", ("break-glass", grant_id, "review"), {"outcome": outcome, "note": note}),
               "/governance/break-glass")
