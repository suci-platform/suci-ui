# Copyright (c) 2026 Ashutosh Sinha. All rights reserved. Sūci UI. Proprietary: see LICENSE.
"""The themes: exactly Drishti's (ids, names, order, default), seeded from Drishti Elements by tools/seed_themes.py, never edited here."""
from __future__ import annotations

import json
from pathlib import Path

WEB = Path(__file__).resolve().parent.parent / "web"
THEMES_FILE = WEB / "static" / "themes" / "themes.json"
_META = json.loads(THEMES_FILE.read_text(encoding="utf-8"))
THEMES = [{"id": t["id"], "label": t["label"], "scheme": t["scheme"]} for t in _META["themes"]]
DEFAULT_THEME = _META["default"]
