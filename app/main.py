# Copyright (c) 2026 Ashutosh Sinha. All rights reserved. Sūci UI. Proprietary: see LICENSE.
"""The FastAPI application: the Sūci shell (landing, sign-in, home; app/shell.py), health, and the Sūci Sutras under /suci (painted by Drishti
Elements through Drishti Rachana).

Run:  uv run uvicorn app.main:app --reload
"""
from pathlib import Path

from drishti_rachana.adapters.fastapi import RachanaRouter
from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles

from app import shell

SUTRAS = Path(__file__).resolve().parent.parent / "sutras"

app = FastAPI(title="Sūci UI", version="0.1.0.dev0")
rachana = RachanaRouter(sutras=SUTRAS)


@rachana.table("shelves", key=["shelf"], title="Shelves")
def shelves():
    """Sprint 0 sample rows. From Release 1 the rows come from Sūci Server over the Rachana Data Protocol, under the reader's Library Card."""
    return [
        {"shelf": "Model Risk", "volumes": 0, "call_number": "ou=Model Risk,ou=Risk,o=Bank"},
        {"shelf": "Credit Policy", "volumes": 0, "call_number": "ou=Credit Policy,ou=Risk,o=Bank"},
    ]


app.include_router(rachana, prefix="/suci")
app.mount("/static", StaticFiles(directory=shell.WEB / "static"), name="static")
app.include_router(shell.router)


@app.get("/health")
def health():
    return {"status": "ok", "product": "Sūci UI"}
