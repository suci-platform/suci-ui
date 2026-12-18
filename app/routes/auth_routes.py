# Copyright (c) 2026 Ashutosh Sinha. All rights reserved. Sūci UI. Proprietary: see LICENSE.
"""Sign-in and sign-out (as drishti-console's routes/auth_routes.py). The console passes the name and password to Sūci Server, which
verifies them; the server opens the session; the cookie names it. Sign-out ends the session on the server, so every console forgets it.
"""
from __future__ import annotations

from fastapi import APIRouter, Form, Request
from fastapi.responses import HTMLResponse, RedirectResponse

from app.core.auth import COOKIE
from app.core.backend import BackendError
from app.routes.common import ident, page, safe_next

router = APIRouter()


@router.get("/login", response_class=HTMLResponse)
def login_form(request: Request, next: str = "/home"):
    if ident(request) is not None:
        return RedirectResponse(safe_next(next), status_code=303)
    return page(request, "login.html", None, next=safe_next(next), error=None, user_name="")


@router.post("/login")
def login(request: Request, user: str = Form(...), password: str = Form(...), next: str = Form("/home")):
    st = request.app.state
    if not st.auth.enabled:
        return RedirectResponse(safe_next(next), status_code=303)
    try:
        st.backend.login(user, password, st.auth.service())
        session = st.backend.open_session(user, st.auth.session_ttl, st.auth.service())
    except BackendError as e:
        error = "That user and password do not match." if e.status in (401, 403) else "Sūci Server is not answering; try again shortly."
        return page(request, "login.html", None, status_code=401 if e.status in (401, 403) else 503, next=safe_next(next), error=error, user_name=user)
    r = RedirectResponse(safe_next(next), status_code=303)
    r.set_cookie(COOKIE, st.auth.cookie_for(session), max_age=st.auth.session_ttl, httponly=True, samesite="lax", secure=st.auth.secure_cookie)
    return r


@router.post("/logout")
def logout(request: Request):
    st = request.app.state
    body = st.auth.claimed(request.cookies.get(COOKIE))
    if body:
        try:
            st.backend.end_session(body["j"], st.auth.service())
        except BackendError:
            pass                                          # the cookie is dropped anyway; the session expires on the server
        st.auth.forget(body["j"])
    r = RedirectResponse("/?signedout=1", status_code=303)
    r.delete_cookie(COOKIE)
    return r
