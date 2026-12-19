# Copyright (c) 2026 Ashutosh Sinha. All rights reserved. Sūci UI. Proprietary: see LICENSE.
"""The settings files' format, read the one way for the server and the console (as drishti-console's core/settings_ini.py; the same
rules as Sūci Tools' Java SettingsFile). One absolute path, or several joined by commas (a later file wins); never searched for, never
relative to the working folder. One key=value per line; blank lines and lines starting with # or ; are comments; a section whose name has a
dot ([suci.database]) is a namespace that prefixes its keys, a section without a dot ([roots]) is a label whose keys are full names.
Standard library only."""
from __future__ import annotations

import re
from pathlib import Path

SECRET = re.compile(r"(?i)(^|[._-])(password|passwd|passphrase|secret|secrets|token|credential|credentials|apikey|api-key|private-key|key)($|[._-])")
MASK = "••••"


class SettingsError(ValueError):
    """A settings file is relative, missing, unreadable or malformed; the message says which and where."""


def files(named: str) -> list[Path]:
    out = []
    for part in str(named).split(","):
        part = part.strip()
        if not part:
            continue
        p = Path(part)
        if not p.is_absolute():
            raise SettingsError(f"a settings file must be a full absolute path, got \"{part}\" (it is never searched for)")
        if not p.is_file():
            raise SettingsError(f"{p} is not a file")
        out.append(p)
    return out


def read(path: Path) -> dict[str, str]:
    out: dict[str, str] = {}
    prefix = ""
    for n, raw in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
        line = raw.strip()
        if not line or line[0] in "#;":
            continue
        if line.startswith("[") and line.endswith("]"):
            name = line[1:-1].strip()
            prefix = name + "." if "." in name else ""
            continue
        if "=" not in line:
            raise SettingsError(f"{path}:{n}: not key=value: {line}")
        k, v = line.split("=", 1)
        out[prefix + k.strip()] = v.strip()
    return out


def read_all(named: str) -> dict[str, str]:
    """The entries of every file named, a later file beating an earlier one."""
    out: dict[str, str] = {}
    for f in files(named):
        out.update(read(f))
    return out


def source_of(named: str, key: str) -> str | None:
    """The last file of the list that sets ``key`` (the one whose value holds)."""
    found = None
    for f in files(named):
        if key in read(f):
            found = str(f)
    return found


def pop_option(argv: list[str]) -> tuple[list[str], str | None]:
    """argv without --settings <paths> / --settings=<paths>, and the value (None when absent)."""
    rest, path = [], None
    it = iter(argv)
    for a in it:
        if a == "--settings":
            path = next(it, None)
            if path is None:
                raise SettingsError("--settings needs the absolute path of the settings file")
        elif a.startswith("--settings="):
            path = a.split("=", 1)[1]
        else:
            rest.append(a)
    return rest, path


def shown(key: str, value) -> str:
    """A value as logs may show it: secrets as ••••."""
    return MASK if SECRET.search(key or "") else str(value)
