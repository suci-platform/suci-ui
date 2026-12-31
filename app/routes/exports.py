# Copyright (c) 2026 Ashutosh Sinha. All rights reserved. Sūci UI. Proprietary: see LICENSE.
"""What every export and download of the console carries under the server's demo mark (S18): the `X-Suci-Data` header and a file name
that starts with `demo-data-`. Only the headers change: the bytes are the server's signed originals and are never stamped."""
from __future__ import annotations

import re

from fastapi import Request

from app.core import shell_model
from app.core.backend import BackendError

PREFIX = "demo-data-"
# filename="quoted", filename=token, filename*=charset'language'value; an RFC 2047 word keeps its "=?UTF-8?Q?" in front of the prefix
_NAME = re.compile(r"""(?P<lead>(?<![\w*-])filename\*\s*=\s*[^';]*'[^';]*'|(?<![\w*-])filename\s*=\s*(?:"(?:=\?[^?"]+\?[Qq]\?)?|))(?P<start>demo-data-)?""",
                   re.IGNORECASE)


def demo_names(disposition: str) -> str:
    """The Content-Disposition with every file name in it prefixed; one that names no file is given one."""
    out, found = _NAME.subn(lambda m: m.group("lead") + PREFIX, disposition)
    return out if found else f'{disposition}; filename="{PREFIX}export"'


def export_headers(request: Request, who, headers: dict) -> dict:
    """`headers` (which hold Content-Disposition) as they are, or marked when the server says it runs on demo data."""
    try:
        demo = (request.app.state.backend.shell(who) or {}).get("demo")
    except BackendError:
        demo = False
    if not demo:
        return headers
    return {**headers, "Content-Disposition": demo_names(headers["Content-Disposition"]), "X-Suci-Data": shell_model.DEMO_LABEL}
