# Copyright (c) 2026 Ashutosh Sinha. All rights reserved. Sūci UI. Proprietary: see LICENSE.
"""The Time Machine's pair (S14 §5): (validAt, knownAt), what was in force and what Sūci knew. It travels in the URL from page to page. The
console only reads it, gives it to Sūci Server and writes it into links: what may be seen at an instant is the server's answer.
"""
from __future__ import annotations

import datetime as dt
import re
from dataclasses import dataclass
from urllib.parse import urlencode

_LOCAL = re.compile(r"^\d{4}-\d\d-\d\dT\d\d:\d\d(:\d\d(\.\d+)?)?$")


def utc(value: str | None) -> str:
    """A datetime-local field has no zone: the forms say UTC. Anything else is passed on as typed, for the server to accept or refuse."""
    value = (value or "").strip()
    return value + (":00" if len(value) == 16 else "") + "Z" if _LOCAL.match(value) else value


def _field(value: str) -> str:
    """The instant as a datetime-local value. A fraction of a second is rounded up, so sending the form again never lands before a mark."""
    value = value.removesuffix("Z")
    if "." in value:
        try:
            return (dt.datetime.fromisoformat(value.split(".")[0]) + dt.timedelta(seconds=1)).isoformat()
        except ValueError:
            return value
    return value


@dataclass(frozen=True)
class Pair:
    valid_at: str = ""
    known_at: str = ""

    @property
    def on(self) -> bool:
        return bool(self.valid_at or self.known_at)

    @property
    def params(self) -> dict:
        return {k: v for k, v in (("validAt", self.valid_at), ("knownAt", self.known_at)) if v}

    @property
    def query(self) -> str:
        """What to add to a link that already has a query: "" or "&validAt=…&knownAt=…"."""
        return "&" + urlencode(self.params) if self.on else ""

    @property
    def local_valid(self) -> str:
        return _field(self.valid_at)

    @property
    def local_known(self) -> str:
        return _field(self.known_at)


def pair(valid_at: str | None = "", known_at: str | None = "") -> Pair:
    return Pair(utc(valid_at), utc(known_at))
