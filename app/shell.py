# Copyright (c) 2026 Ashutosh Sinha. All rights reserved. Sūci UI. Proprietary: see LICENSE.
"""The Sūci shell: the landing page, sign-in and sign-out, the signed-in home and its top bar.

Sign-in here is the **development** sign-in: users come from SUCI_UI_USERS ("name:password:role,..."; default "demo:demo:Reader"), and
the session is an HMAC-signed cookie (key from SUCI_UI_SECRET, else random per start). Entra ID / OIDC replaces it in Sprint 2; the
pages, the cookie checks and the top bar stay.
"""
from __future__ import annotations

import base64
import datetime as dt
import hashlib
import hmac
import json
import os
import secrets
import time
from dataclasses import dataclass
from pathlib import Path

from fastapi import APIRouter, Form, Request
from fastapi.responses import HTMLResponse, RedirectResponse
from fastapi.templating import Jinja2Templates

WEB = Path(__file__).resolve().parent / "web"
templates = Jinja2Templates(directory=WEB / "templates")
VERSION = "0.1.0.dev0"
COOKIE = "suci_session"
SESSION_SECONDS = 8 * 3600

THEMES_FILE = WEB / "static" / "themes" / "themes.json"
_THEMES_META = json.loads(THEMES_FILE.read_text(encoding="utf-8"))
#: the themes, exactly Drishti's (ids, names, order, default): seeded by tools/seed_themes.py, never edited here
THEMES = [{"id": t["id"], "label": t["label"], "scheme": t["scheme"]} for t in _THEMES_META["themes"]]
DEFAULT_THEME = _THEMES_META["default"]

QUESTIONS = [
    {"q": "Unsecured limit for a non-bank financial group?", "a": "EUR 50,000,000",
     "src": "cn=Counterparty Credit Policy,…@7 §4.2", "rcpt": "rcpt-7Q2M", "asof": "2027-03-14"},
    {"q": "And on 1 October 2026?", "a": "EUR 40,000,000", "src": "cn=Counterparty Credit Policy,…@6 §4.2", "rcpt": "rcpt-K81P", "asof": "2026-10-01"},
    {"q": "Which models are overdue for validation?", "a": "PD-SME-v4, LGD-CRE-v2, EAD-Cards-v1",
     "src": "cn=Model Inventory,ou=Model Risk,…@4", "rcpt": "rcpt-3HXA", "asof": "2027-03-14"},
]

MENUS = [
    {"label": "Library", "items": [
        {"href": "/stacks", "icon": "library", "label": "Stacks", "note": "Browse the Directory, add nodes, upload"},
        {"href": "/shelves", "icon": "shelf", "label": "Shelves", "note": "Focus groups across nodes and ontologies"},
        {"href": "/rooms", "icon": "room", "label": "Reading Rooms", "note": "A Shelf, its graph and the Librarian"},
        "-",
        {"href": "/time-machine", "icon": "time", "label": "Time Machine", "note": "Everything as of any date"}]},
    {"label": "Dock", "items": [
        {"href": "/dock", "icon": "dock", "label": "Receiving Dock", "note": "Uploads and their progress"},
        {"href": "/hold", "icon": "shield", "label": "Hold Shelf", "note": "Editions that failed validation"}]},
    {"label": "Graph", "items": [
        {"href": "/graph", "icon": "graph", "label": "Graph explorer", "note": "Query and visualise, scoped to you"},
        {"href": "/ontologies", "icon": "spark", "label": "Ontologies", "note": "Editions and bindings to nodes"}]},
    {"label": "Compliance", "items": [
        {"href": "/obligations", "icon": "scale", "label": "Obligations", "note": "Regulation-as-Code"},
        {"href": "/exam", "icon": "exam", "label": "Exam Room", "note": "A bounded room for examiners"},
        {"href": "/receipts", "icon": "receipt", "label": "Answer Receipts", "note": "Verify and replay"}]},
    {"label": "Admin", "items": [
        {"href": "/admin/people", "icon": "users", "label": "People and groups", "note": ""},
        {"href": "/admin/roles", "icon": "key", "label": "Roles", "note": "Scoped, dated, separated duties"},
        {"href": "/admin/access", "icon": "shield", "label": "Access explorer", "note": "Who can see what, as of when"},
        {"href": "/admin/approvals", "icon": "check", "label": "Approvals", "note": "Four eyes on every change"},
        {"href": "/admin/audit", "icon": "audit", "label": "Audit log", "note": ""},
        "-",
        {"href": "/admin/cluster", "icon": "server", "label": "Cluster", "note": "Members, leases, balance"}]},
]

TILES = [
    {"href": "/rooms", "icon": "room", "title": "Reading Rooms", "text": "Pick up where you left off."},
    {"href": "/stacks", "icon": "library", "title": "Stacks", "text": "Browse, add a node, upload a document."},
    {"href": "/graph", "icon": "graph", "title": "Graph explorer", "text": "Ask in SPARQL or plain words."},
    {"href": "/time-machine", "icon": "time", "title": "Time Machine", "text": "See any answer as it was."},
]

EDITIONS = [
    {"cn": "cn=Counterparty Credit Policy,ou=Credit Risk,ou=Risk,o=Bank of Example", "ed": 7, "date": "2027-03-01", "what": "NBFI limit EUR 40m → 50m; CRO approval above 25%"},
    {"cn": "cn=Market Risk Limits Policy,ou=Market Risk,ou=Risk,o=Bank of Example", "ed": 5, "date": "2027-02-15", "what": "Rates VaR 12m → 10m; 17 answers recalled"},
    {"cn": "cn=Model Inventory,ou=Model Risk,ou=Risk,o=Bank of Example", "ed": 4, "date": "2027-02-01", "what": "3 models overdue for validation"},
]


# ------------------------------------------------------------------------------------------------------------------------------ users
@dataclass(frozen=True)
class User:
    name: str
    display: str
    role: str
    theme: str | None = None

    @property
    def initial(self) -> str:
        return self.display[:1].upper()


def _users() -> dict[str, tuple[str, str]]:
    raw = os.environ.get("SUCI_UI_USERS", "demo:demo:Reader")
    out = {}
    for item in raw.split(","):
        parts = item.strip().split(":")
        if len(parts) >= 2 and parts[0]:
            out[parts[0]] = (parts[1], parts[2] if len(parts) > 2 else "Reader")
    return out


_KEY = (os.environ.get("SUCI_UI_SECRET") or secrets.token_hex(32)).encode()


def _sign(payload: dict) -> str:
    body = base64.urlsafe_b64encode(json.dumps(payload, separators=(",", ":")).encode()).decode()
    mac = hmac.new(_KEY, body.encode(), hashlib.sha256).hexdigest()
    return f"{body}.{mac}"


def _verify(token: str | None) -> dict | None:
    if not token or "." not in token:
        return None
    body, mac = token.rsplit(".", 1)
    if not hmac.compare_digest(mac, hmac.new(_KEY, body.encode(), hashlib.sha256).hexdigest()):
        return None
    try:
        data = json.loads(base64.urlsafe_b64decode(body.encode()))
    except ValueError:
        return None
    return data if data.get("exp", 0) > time.time() else None


def current_user(request: Request) -> User | None:
    d = _verify(request.cookies.get(COOKIE))
    if not d:
        return None
    users = _users()
    if d["u"] not in users:                       # removed since: the session ends
        return None
    return User(d["u"], d["u"].capitalize(), users[d["u"]][1])


def _safe_next(n: str | None) -> str:
    return n if n and n.startswith("/") and not n.startswith("//") else "/home"


# ----------------------------------------------------------------------------------------------------------------------------- routes
router = APIRouter()


def _ctx(request: Request, **kw):
    base = {"request": request, "user": current_user(request), "themes": THEMES, "default_theme": DEFAULT_THEME, "version": VERSION,
            "menus": MENUS, "as_of": dt.date.today().isoformat(), "cluster": {"server": "suci-1", "members": 3}}   # the top bar, on every page
    return {**base, **kw}


@router.get("/", response_class=HTMLResponse)
def landing(request: Request):
    return templates.TemplateResponse(request, "landing.html", _ctx(request, questions=QUESTIONS, signed_out=request.query_params.get("signedout") == "1"))


@router.get("/login", response_class=HTMLResponse)
def login_form(request: Request, next: str = "/home"):
    if current_user(request):
        return RedirectResponse(_safe_next(next), status_code=303)
    return templates.TemplateResponse(request, "login.html", _ctx(request, next=_safe_next(next), error=None, user_name="",
                                                                   dev_mode="SUCI_UI_USERS" not in os.environ))


@router.post("/login")
def login(request: Request, user: str = Form(...), password: str = Form(...), next: str = Form("/home")):
    known = _users().get(user)
    if not known or not hmac.compare_digest(known[0].encode(), password.encode()):
        ctx = _ctx(request, next=_safe_next(next), error="That user and password do not match.", user_name=user, dev_mode="SUCI_UI_USERS" not in os.environ)
        return templates.TemplateResponse(request, "login.html", ctx, status_code=401)
    r = RedirectResponse(_safe_next(next), status_code=303)
    r.set_cookie(COOKIE, _sign({"u": user, "exp": int(time.time()) + SESSION_SECONDS}), max_age=SESSION_SECONDS,
                 httponly=True, samesite="lax", secure=request.url.scheme == "https")
    return r


@router.post("/logout")
def logout():
    r = RedirectResponse("/?signedout=1", status_code=303)
    r.delete_cookie(COOKIE)
    return r


@router.get("/home", response_class=HTMLResponse)
def home(request: Request):
    u = current_user(request)
    if not u:
        return RedirectResponse("/login?next=/home", status_code=303)
    return templates.TemplateResponse(request, "home.html", _ctx(request, tiles=TILES, editions=EDITIONS))
