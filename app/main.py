# Copyright (c) 2026 Ashutosh Sinha. All rights reserved. Sūci UI. Proprietary: see LICENSE.
"""The console's ASGI entry point: `uvicorn app.main:app` with the layered settings (core/config.py; the settings files from
SUCI_CONSOLE_ARGV, set by run_suci_web.py). Start it with run_suci_web.py, as drishti-console with run_drishti_web.py.
"""
import json
import os

from app.core.app import create_app
from app.core.config import load_settings

ARGV = "SUCI_CONSOLE_ARGV"

app = create_app(load_settings(argv=json.loads(os.environ.get(ARGV, "[]"))))
