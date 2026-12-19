# Copyright (c) 2026 Ashutosh Sinha. All rights reserved. Sūci UI. Proprietary: see LICENSE.
"""Runs the console (as drishti-console's run_drishti_web.py). Settings: config/application.yaml, config/application.local.yaml, the
console.* keys of the settings files, the environment, then the arguments (core/config.py).

    python run_suci_web.py --settings /etc/suci/base.ini,/etc/suci/secrets.ini [--server.port=19480] [--backend.urls=URL,...]
    python run_suci_web.py --dev        # development: a Sūci Server on 127.0.0.1:19490 with the development token secret below

--dev fills only what nothing else set, with secrets that are public: never for production.
"""
import json
import os
import shutil
import sys
import tempfile
from pathlib import Path

from app.core import settings_ini
from app.core.config import load_settings

DEV_TOKEN_SECRET = "dev-only-token-secret-0123456789abcdef"
DEV_SESSION_SECRET = "dev-only-session-secret-0123456789abcdef"


def own_temp_folder() -> Path:
    """The console's temporary files (uploads over 1 MB are spooled to disk) stay in its own folder, never in the system's /tmp:
    SUCI_TEMP_DIR, or tmp/ beside this file. Our own tmp/ is emptied at start (what a killed run left); a folder named by the
    operator may be shared and is never emptied."""
    named = os.environ.get("SUCI_TEMP_DIR", "").strip()
    tmp = Path(named) if named else Path(__file__).resolve().parent / "tmp"
    if not named and tmp.is_dir():
        shutil.rmtree(tmp, ignore_errors=True)
    tmp.mkdir(parents=True, exist_ok=True)
    os.environ["TMPDIR"] = str(tmp)
    tempfile.tempdir = str(tmp)
    return tmp


def main(argv: list[str]) -> None:
    print(f"temp folder {own_temp_folder()}")
    dev = "--dev" in argv
    argv = [a for a in argv if a != "--dev"]
    if dev:
        os.environ.setdefault("SUCI_TOKEN_SECRET", DEV_TOKEN_SECRET)
        os.environ.setdefault("SUCI_SESSION_SECRET", DEV_SESSION_SECRET)
        os.environ.setdefault("SUCI_SECURE_COOKIE", "false")
    settings = load_settings(argv=argv).check()
    for f in settings.files_read:
        print(f"settings file {f}")
    for k, v in settings.shown().items():
        print(f"  {k} = {v}")
    os.environ["SUCI_CONSOLE_ARGV"] = json.dumps(argv)          # app.main reads the same layers in the server process
    import uvicorn
    uvicorn.run("app.main:app", host=str(settings.get("server.host", "127.0.0.1")), port=int(settings.get("server.port", 19480)))


if __name__ == "__main__":
    main(sys.argv[1:])
