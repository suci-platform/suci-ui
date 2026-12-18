# Copyright (c) 2026 Ashutosh Sinha. All rights reserved. Sūci UI. Proprietary: see LICENSE.
"""The console's settings, from the environment (as drishti-console's core/config.py, without the YAML layers it does not need yet).

| Variable | Meaning |
|---|---|
| SUCI_UI_SERVERS | Comma-separated seed addresses of Sūci servers; the rest of the cluster is learnt from them (default http://localhost:17490) |
| SUCI_UI_AUTH | "on" (default) or "off": off is development only, and the server must have auth.enabled false too |
| SUCI_UI_TOKEN_SECRET | Shared with the server's auth.token-secret: signs the short-lived token sent with every call |
| SUCI_UI_SESSION_SECRET | Signs the session cookie (at least 32 characters) |
| SUCI_UI_SECURE_COOKIE | "on" (default) sends the cookie over HTTPS only; "off" for http://localhost |
| SUCI_UI_ZONE | This console's zone, to prefer servers in the same one |
"""
from __future__ import annotations

import os
from dataclasses import dataclass, field


def _on(name: str, default: str) -> bool:
    return os.environ.get(name, default).strip().lower() in ("on", "true", "1", "yes")


@dataclass(frozen=True)
class Settings:
    servers: list[str] = field(default_factory=lambda: ["http://localhost:17490"])
    auth_enabled: bool = True
    token_secret: str = ""
    session_secret: str = ""
    secure_cookie: bool = True
    zone: str | None = None
    session_hours: int = 10
    token_ttl_seconds: int = 300
    recheck_seconds: float = 10.0

    def check(self) -> "Settings":
        if self.auth_enabled and len(self.session_secret) < 32:
            raise RuntimeError("SUCI_UI_SESSION_SECRET must be at least 32 characters when sign-in is on")
        if self.auth_enabled and len(self.token_secret) < 32:
            raise RuntimeError("SUCI_UI_TOKEN_SECRET must be at least 32 characters (the server's auth.token-secret)")
        return self


def load_settings() -> Settings:
    servers = [s.strip().rstrip("/") for s in os.environ.get("SUCI_UI_SERVERS", "http://localhost:17490").split(",") if s.strip()]
    return Settings(servers=servers, auth_enabled=_on("SUCI_UI_AUTH", "on"), token_secret=os.environ.get("SUCI_UI_TOKEN_SECRET", ""),
                    session_secret=os.environ.get("SUCI_UI_SESSION_SECRET", ""), secure_cookie=_on("SUCI_UI_SECURE_COOKIE", "on"),
                    zone=os.environ.get("SUCI_UI_ZONE") or None).check()
