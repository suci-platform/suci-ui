# Copyright (c) 2026 Ashutosh Sinha. All rights reserved. Sūci UI. Proprietary: see LICENSE.
"""Sign-in, sessions and server tokens (as drishti-console's core/auth.py).

* Users are managed by Sūci Server. The console verifies a sign-in by calling POST /api/v1/auth/login with its own short-lived *service*
  token; it never sees password hashes.
* Every sign-in opens a *session* on the server (POST /api/v1/auth/sessions). The cookie is signed and expiring (HMAC-SHA256 with the
  session secret) and carries the session id with the user's name; any console instance serves any user. Per request the console asks the
  server whether the session still stands and who the user is now (roles, powers, admin), cached for recheck_seconds: signing out,
  disabling or demoting takes effect within that time everywhere, and at once on the console where it was done.
* For every backend call the console mints a short-lived HS256 token (the token secret, shared with the server) carrying the user.

With sign-in off (development only) everyone is the server's development user.
"""
from __future__ import annotations

import base64
import hashlib
import hmac
import json
import time
from dataclasses import dataclass, field

COOKIE = "suci_session"
DEV_USER = "suci-dev-admin"
_UNREACHABLE = object()


@dataclass(frozen=True)
class Identity:
    user: str
    display: str
    roles: tuple = field(default=())
    powers: tuple = field(default=())
    admin: bool = False                # the server's decision, never worked out here from a role name
    must_change: bool = False
    session: str | None = None
    token: str | None = None
    theme: str | None = None

    def headers(self) -> dict:
        return {"Authorization": f"Bearer {self.token}"} if self.token else {}

    @property
    def initial(self) -> str:
        return self.display[:1].upper()

    @property
    def role(self) -> str:
        """What the account menu shows: the person's roles, as the server names them."""
        return ", ".join(r.replace("-", " ").capitalize() for r in self.roles) or "No role"


def _b64(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode()


def _unb64(text: str) -> bytes:
    return base64.urlsafe_b64decode(text + "=" * (-len(text) % 4))


def mint_token(sub: str, roles, secret: str, ttl: int) -> str:
    header = _b64(json.dumps({"alg": "HS256", "typ": "JWT"}, separators=(",", ":")).encode())
    claims = _b64(json.dumps({"sub": sub, "roles": list(roles), "exp": int(time.time()) + ttl}, separators=(",", ":")).encode())
    sig = hmac.new(secret.encode(), f"{header}.{claims}".encode(), hashlib.sha256).digest()
    return f"{header}.{claims}.{_b64(sig)}"


class Auth:
    """Sessions and tokens for one console process."""

    def __init__(self, settings):
        self.enabled = bool(settings.get("auth.enabled", True))
        self.session_secret = str(settings.get("auth.session_secret") or "")
        self.token_secret = str(settings.get("auth.token_secret") or "")
        self.token_ttl = int(settings.get("auth.token_ttl_seconds", 300))
        self.session_ttl = int(settings.get("auth.session_hours", 10)) * 3600
        self.secure_cookie = bool(settings.get("auth.secure_cookie", True))
        self.recheck = max(0.0, float(settings.get("auth.recheck_seconds", 10)))
        self._checked: dict[str, tuple[float, dict | None]] = {}       # session -> (valid until, the server's answer)
        self.default = Identity(DEV_USER, "Development admin", ("*",), ("*",), admin=True)

    def service(self) -> Identity:
        """The console itself, allowed only to verify sign-ins and open or check sessions."""
        return self._with_token(Identity("console", "Console", ("service",)))

    # ------------------------------------------------------------------------------------------------------------------- sessions
    def _sign(self, payload: str) -> str:
        return _b64(hmac.new(self.session_secret.encode(), payload.encode(), hashlib.sha256).digest())

    def csrf(self, who: Identity) -> str:
        """A form token bound to the session (as the cookie, signed with the session secret): a page from elsewhere cannot forge it."""
        return self._sign("csrf:" + (who.session or who.user))

    def csrf_ok(self, who: Identity, token: str | None) -> bool:
        return bool(token) and hmac.compare_digest(token, self.csrf(who))

    def oidc_cookie(self, state: str) -> str:
        """Ties a provider sign-in to the browser that started it (login CSRF): the state, signed."""
        return self._sign("oidc:" + state)

    def oidc_cookie_ok(self, cookie: str | None, state: str) -> bool:
        return bool(cookie) and hmac.compare_digest(cookie, self.oidc_cookie(state))

    def cookie_for(self, session: dict) -> str:
        """A signed cookie value naming the server's session for a user it has just verified."""
        u = session["user"]
        body = {"u": u["username"], "d": u.get("displayName") or u["username"], "j": session["id"], "x": int(time.time()) + self.session_ttl}
        payload = _b64(json.dumps(body, separators=(",", ":")).encode())
        return f"{payload}.{self._sign(payload)}"

    def claimed(self, cookie: str | None) -> dict | None:
        """What a cookie claims, if it is genuine and current."""
        if not cookie or cookie.count(".") != 1:
            return None
        payload, sig = cookie.split(".")
        if not hmac.compare_digest(sig, self._sign(payload)):
            return None
        try:
            body = json.loads(_unb64(payload))
        except ValueError:
            return None
        return body if int(body.get("x", 0)) > time.time() and body.get("j") else None

    def current(self, cookie: str | None, backend) -> Identity | None:
        """The signed-in person as the server knows them now; None when the cookie is not genuine or the server says the session ended.
        When no server can be reached the cookie's claim stands (no backend call can succeed then anyway)."""
        if not self.enabled:
            return self._with_token(self.default)
        body = self.claimed(cookie)
        if body is None:
            return None
        answer = self._check(body["j"], backend)
        if answer is _UNREACHABLE:
            return self._with_token(Identity(body["u"], body["d"], session=body["j"]))
        if answer is None or answer["user"]["username"] != body["u"]:
            return None
        return self.identity_for(answer, body["j"])

    def identity_for(self, answer: dict, session: str | None) -> Identity:
        u = answer["user"]
        return self._with_token(Identity(u["username"], u.get("displayName") or u["username"], tuple(u.get("roles") or ()),
                                         tuple(u.get("powers") or ()), admin=bool(answer.get("admin")),
                                         must_change=bool(u.get("mustChangePassword")), session=session))

    def _check(self, session: str, backend):
        from app.core.backend import BackendError
        hit = self._checked.get(session)
        if hit and time.monotonic() < hit[0]:
            return hit[1]
        try:
            answer = backend.session(session, self.service())
        except BackendError as e:
            if e.status >= 500:
                return _UNREACHABLE
            answer = None                                # 401/403/404: ended, unknown, or may not sign in
        if len(self._checked) > 20_000:
            self._checked.clear()
        self._checked[session] = (time.monotonic() + self.recheck, answer)
        return answer

    def forget(self, session: str) -> None:
        self._checked.pop(session, None)

    def _with_token(self, ident: Identity) -> Identity:
        if not self.token_secret:
            return ident
        from dataclasses import replace
        return replace(ident, token=mint_token(ident.user, ident.roles, self.token_secret, self.token_ttl))
