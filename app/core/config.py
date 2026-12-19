# Copyright (c) 2026 Ashutosh Sinha. All rights reserved. Sūci UI. Proprietary: see LICENSE.
"""Layered configuration (as drishti-console's core/config.py), lowest first:

1. config/application.yaml (${VAR:default} placeholders resolved from the environment)
2. config/application.local.yaml (git-ignored: the site's own)
3. Admin override rows: the console.* rows Sūci Server keeps (four eyes), read once at start (:meth:`Settings.with_rows`)
4. the console.* keys of the settings files (--settings /abs/a.ini,/abs/b.ini; a later file wins), and the server's suci.profile
5. environment variables (SUCI_CONSOLE__A__B=value for key a.b)
6. command-line arguments (--a.b=value)

Layers 4 to 6 are the launch settings: an Admin row never overrides what the operator launched with. A secret may be given as a
<key>_file twin naming a file whose first line is it. Every key knows where its value came from (:meth:`Settings.origin`).
"""
from __future__ import annotations

import copy
import os
import re
from pathlib import Path
from typing import Any

import yaml

from app.core import settings_ini

CONFIG_DIR = Path(__file__).resolve().parent.parent.parent / "config"
DEV_BACKEND_URL = "http://127.0.0.1:19490"
_PLACEHOLDER = re.compile(r"\$\{([A-Za-z0-9_]+)(?::([^}]*))?\}")
_ENV_PREFIX = "SUCI_CONSOLE__"


class Settings:
    """A read-only view over a nested dict with dotted-key access: settings.get("auth.token_secret"). ``base`` (layers 1-2) and ``launch``
    (layers 4-6) are kept apart so the Admin rows can go between them; ``origins`` names where each key's value came from."""

    def __init__(self, data: dict[str, Any], files_read: list[str] | None = None, base: dict | None = None, launch: dict | None = None,
                 origins: dict[str, str] | None = None):
        self._data = _secret_files(data)
        self.files_read = files_read or []
        self._base = base if base is not None else copy.deepcopy(data)
        self._launch = launch or {}
        self.origins = origins or {}

    def with_rows(self, rows: dict[str, str]) -> "Settings":
        """These settings with the server's Admin rows (console.* keys) between the files and the launch settings."""
        nested: dict[str, Any] = {}
        origins = dict(self.origins)
        for k, v in rows.items():
            if k.startswith("console.") and not settings_ini.SECRET.search(k):
                key = k[len("console."):]
                _set(nested, key, _coerce(v))
                if key not in _flat(self._launch):
                    origins[key] = "Admin override row"
        data = _merge(_merge(copy.deepcopy(self._base), nested), copy.deepcopy(self._launch))
        return Settings(data, self.files_read, self._base, self._launch, origins)

    def origin(self, key: str) -> str:
        return self.origins.get(key, "default")

    def get(self, key: str, default: Any = None) -> Any:
        node: Any = self._data
        for part in key.split("."):
            if not isinstance(node, dict) or part not in node:
                return default
            node = node[part]
        return default if node is None or node == "" else node

    def flat(self) -> dict[str, Any]:
        return _flat(self._data)

    def shown(self) -> dict[str, str]:
        """Every key with secrets as ••••, for the start-up log."""
        return {k: settings_ini.shown(k, v) for k, v in sorted(self.flat().items())}

    @property
    def servers(self) -> list[str]:
        urls = str(self.get("backend.urls") or DEV_BACKEND_URL)
        return [u.strip().rstrip("/") for u in urls.split(",") if u.strip()]

    def check(self) -> "Settings":
        if str(self.get("profile") or "").lower() == "production":          # the production standard (as Drishti's production.py)
            refusals = []
            if not self.get("auth.enabled", True):
                refusals.append("sign-in is off (auth.enabled=false)")
            if not self.get("auth.secure_cookie", True):
                refusals.append("the session cookie is not HTTPS-only (auth.secure_cookie=false)")
            if not str(self.get("backend.urls") or "").strip():
                refusals.append("no Sūci server is named (backend.urls; production has no default server)")
            if refusals:
                raise RuntimeError("the production profile refuses to start: " + "; ".join(refusals))
        if self.get("auth.enabled", True):
            if len(str(self.get("auth.session_secret") or "")) < 32:
                raise RuntimeError("auth.session_secret must be at least 32 characters when sign-in is on (secrets.ini [console.auth] or SUCI_SESSION_SECRET)")
            if len(str(self.get("auth.token_secret") or "")) < 32:
                raise RuntimeError("auth.token_secret must be at least 32 characters: the server's suci.auth.token-secret (or SUCI_TOKEN_SECRET)")
        return self


def _interpolate(v: Any) -> Any:
    if isinstance(v, dict):
        return {k: _interpolate(x) for k, x in v.items()}
    if isinstance(v, list):
        return [_interpolate(x) for x in v]
    if isinstance(v, str):
        whole = _PLACEHOLDER.fullmatch(v.strip())
        out = _PLACEHOLDER.sub(lambda m: os.environ.get(m.group(1), m.group(2) or ""), v)
        return _coerce(out) if whole else out
    return v


def _coerce(v: Any) -> Any:
    if not isinstance(v, str):
        return v
    low = v.strip().lower()
    if low in ("true", "false"):
        return low == "true"
    if re.fullmatch(r"-?\d+", v.strip()):
        return int(v)
    if re.fullmatch(r"-?\d+\.\d+", v.strip()):
        return float(v)
    return v


def _set(d: dict, dotted: str, value: Any) -> None:
    parts = dotted.split(".")
    for p in parts[:-1]:
        d = d.setdefault(p, {})
    d[parts[-1]] = value


def _merge(base: dict, over: dict) -> dict:
    for k, v in over.items():
        if isinstance(v, dict) and isinstance(base.get(k), dict):
            _merge(base[k], v)
        else:
            base[k] = v
    return base


def _flat(d: dict, prefix: str = "") -> dict[str, Any]:
    out: dict[str, Any] = {}
    for k, v in d.items():
        if isinstance(v, dict):
            out.update(_flat(v, f"{prefix}{k}."))
        else:
            out[f"{prefix}{k}"] = v
    return out


def _secret_files(data: dict) -> dict:
    """<key>_file twins of secrets: the file's first line becomes the key's value; the twin is dropped."""
    out = copy.deepcopy(data)
    for k, v in _flat(data).items():
        if k.endswith("_file") and settings_ini.SECRET.search(k[:-5]):
            parts = k.split(".")
            node = out
            for p in parts[:-1]:
                node = node[p]
            node.pop(parts[-1], None)
            if v:
                try:
                    text = Path(str(v)).read_text(encoding="utf-8")
                except OSError as e:
                    raise RuntimeError(f"{k}: cannot read the secret file {v} ({e.strerror})") from None
                _set(out, k[:-5], text.split("\n", 1)[0].rstrip())
    return out


def load_settings(config_dir: Path = CONFIG_DIR, argv: list[str] | None = None, environ: dict[str, str] | None = None) -> Settings:
    env = os.environ if environ is None else environ
    try:
        argv, named = settings_ini.pop_option(list(argv or []))
        entries = settings_ini.read_all(named) if named else {}
    except settings_ini.SettingsError as e:
        raise SystemExit(f"[FAIL] the settings file: {e}") from None
    old = dict(os.environ)
    if environ is not None:                       # placeholders resolve from the given environment (tests)
        os.environ.clear()
        os.environ.update(environ)
    try:
        layers = [_interpolate(yaml.safe_load(p.read_text(encoding="utf-8")) or {}) if p.exists() else {}
                  for p in (Path(config_dir) / "application.yaml", Path(config_dir) / "application.local.yaml")]
    finally:
        if environ is not None:
            os.environ.clear()
            os.environ.update(old)
    data = _merge(copy.deepcopy(layers[0]), layers[1])
    origins = {k: "application.yaml" for k in _flat(layers[0])}
    origins.update({k: "application.local.yaml" for k in _flat(layers[1])})
    launch: dict[str, Any] = {}
    for k, v in entries.items():                  # the server's files: only the console.* keys, without the prefix
        if k.startswith("console."):
            _set(launch, k[len("console."):], _coerce(v))
            origins[k[len("console."):]] = f"settings file {settings_ini.source_of(named, k)}"
    if entries.get("suci.profile") and not env.get("SUCI_PROFILE"):   # the one profile name of the server and the console
        _set(launch, "profile", entries["suci.profile"])
        origins["profile"] = f"settings file {settings_ini.source_of(named, 'suci.profile')} (suci.profile)"
    for k, v in env.items():
        if k.startswith(_ENV_PREFIX):
            key = k[len(_ENV_PREFIX):].lower().replace("__", ".")
            _set(launch, key, _coerce(v))
            origins[key] = f"environment {k}"
    for a in argv:
        if a.startswith("--") and "=" in a:
            k, v = a[2:].split("=", 1)
            _set(launch, k, _coerce(v))
            origins[k] = "argument"
    return Settings(_merge(copy.deepcopy(data), copy.deepcopy(launch)), [str(p) for p in settings_ini.files(named)] if named else [],
                    base=data, launch=launch, origins=origins)
