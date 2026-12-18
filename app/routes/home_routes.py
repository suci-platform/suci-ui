# Copyright (c) 2026 Ashutosh Sinha. All rights reserved. Sūci UI. Proprietary: see LICENSE.
"""The landing page (public) and Home (signed in): drawn from the server's shell model; the console decides nothing."""
from __future__ import annotations

from fastapi import APIRouter, Request
from fastapi.responses import HTMLResponse, RedirectResponse

from app.routes.common import ident, page

router = APIRouter()

#: the landing page's replay (public product copy, not data): what an Answer Receipt looks like
QUESTIONS = [
    {"q": "Unsecured limit for a non-bank financial group?", "a": "EUR 50,000,000",
     "src": "cn=Counterparty Credit Policy,…@7 §4.2", "rcpt": "rcpt-7Q2M", "asof": "2027-03-14"},
    {"q": "And on 1 October 2026?", "a": "EUR 40,000,000", "src": "cn=Counterparty Credit Policy,…@6 §4.2", "rcpt": "rcpt-K81P", "asof": "2026-10-01"},
    {"q": "Who approved the change?", "a": "Chief Risk Officer, 2027-02-27", "src": "Edition @7 attestation", "rcpt": "rcpt-W3ZD", "asof": "2027-03-14"},
]


@router.get("/", response_class=HTMLResponse)
def landing(request: Request):
    return page(request, "landing.html", ident(request), questions=QUESTIONS, signed_out=request.query_params.get("signedout") == "1")


@router.get("/home", response_class=HTMLResponse)
def home(request: Request):
    who = ident(request)
    if who is None:
        return RedirectResponse("/login?next=/home", status_code=303)
    return page(request, "home.html", who, editions=[])
