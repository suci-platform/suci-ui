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


OIDC_COOKIE = "suci_oidc"


def _sso(request: Request) -> dict | None:
    """The provider sign-in the server offers ({label}), or None: the server decides, the console only shows the button."""
    st = request.app.state
    if not st.auth.enabled:
        return None
    try:
        return (st.backend.auth_methods(st.auth.service()) or {}).get("oidc")
    except BackendError:
        return None


def _demo_people(request: Request) -> list | None:
    """S18: under the demo mark, the demo people and their roles (never a password); None otherwise."""
    st = request.app.state
    if not st.auth.enabled:
        return None
    try:
        return st.backend.demo_people(st.auth.service())
    except BackendError:
        return None


def _login_page(request: Request, next: str, error: str | None = None, status_code: int = 200, user_name: str = ""):
    return page(request, "login.html", None, status_code=status_code, next=safe_next(next), error=error, user_name=user_name, sso=_sso(request),
                demo_people=_demo_people(request))


@router.get("/login", response_class=HTMLResponse)
def login_form(request: Request, next: str = "/home"):
    if ident(request) is not None:
        return RedirectResponse(safe_next(next), status_code=303)
    return _login_page(request, next)


@router.get("/login/oidc")
def oidc_login(request: Request, next: str = "/home"):
    """Off to the provider: the server makes the state, nonce and PKCE verifier; this browser keeps the state in a signed cookie."""
    st = request.app.state
    try:
        go = st.backend.oidc_start(safe_next(next), st.auth.service())
    except BackendError as e:
        return _login_page(request, next, "Sign-in with your organisation is not available right now.", 503 if e.status >= 500 else 400)
    r = RedirectResponse(go["authorizeUrl"], status_code=303)
    r.set_cookie(OIDC_COOKIE, st.auth.oidc_cookie(go["state"]), max_age=600, httponly=True, samesite="lax", secure=st.auth.secure_cookie,
                 path="/login/oidc")
    return r


@router.get("/login/oidc/callback")
def oidc_callback(request: Request, state: str = "", code: str = "", error: str = "", error_description: str = ""):
    """Back from the provider: only the browser that started this sign-in may finish it; the server checks the rest."""
    st = request.app.state
    if error:
        return _forget_oidc(_login_page(request, "/home", f"Your organisation's sign-in said no: {error_description or error}.", 401))
    if not state or not code or not st.auth.oidc_cookie_ok(request.cookies.get(OIDC_COOKIE), state):
        return _forget_oidc(_login_page(request, "/home", "This sign-in did not start in this browser, or took too long. Please try again.", 400))
    try:
        done = st.backend.oidc_finish(state, code, st.auth.service())
        session = st.backend.open_session(done["user"]["username"], st.auth.session_ttl, st.auth.service())
    except BackendError as e:
        words = {401: "Your organisation's sign-in could not be confirmed. Please try again.",
                 403: e.detail if e.code == "SUC-1003" else "You may not sign in here."}.get(e.status, "Sūci Server is not answering; try again shortly.")
        return _forget_oidc(_login_page(request, "/home", words, e.status if e.status in (401, 403) else 503))
    r = RedirectResponse(safe_next(done.get("returnTo")), status_code=303)
    r.set_cookie(COOKIE, st.auth.cookie_for(session), max_age=st.auth.session_ttl, httponly=True, samesite="lax", secure=st.auth.secure_cookie)
    return _forget_oidc(r)


def _forget_oidc(response):
    response.delete_cookie(OIDC_COOKIE, path="/login/oidc")
    return response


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
        return _login_page(request, next, error, 401 if e.status in (401, 403) else 503, user)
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
