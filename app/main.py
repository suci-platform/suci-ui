# Copyright (c) 2026 Ashutosh Sinha. All rights reserved. Sūci UI. Proprietary: see LICENSE.
"""The console's ASGI entry point: `uvicorn app.main:app` with the settings from the environment (core/config.py).
For development without any setup, run `python run_suci_web.py`.
"""
from app.core.app import create_app

app = create_app()
