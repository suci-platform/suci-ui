# Copyright (c) 2026 Ashutosh Sinha. All rights reserved. Sūci UI. Proprietary: see LICENSE.
"""Runs the console for development (port 19480; Sūci Server on 19490: Sūci's own range, beside Drishti's 17480/18480) (as drishti-console's run_drishti_web.py): against a Sūci Server on http://localhost:19490 whose
suci.yaml has auth.token-secret set to the development secret below. Never for production: the secrets are public.

    python run_suci_web.py [--port 19480] [--server http://localhost:19490]
"""
import argparse
import os

DEV_TOKEN_SECRET = "dev-only-token-secret-0123456789abcdef"


def main() -> None:
    p = argparse.ArgumentParser(description="Run the Sūci console for development")
    p.add_argument("--port", type=int, default=19480)
    p.add_argument("--server", default="http://localhost:19490")
    a = p.parse_args()
    os.environ.setdefault("SUCI_UI_SERVERS", a.server)
    os.environ.setdefault("SUCI_UI_TOKEN_SECRET", DEV_TOKEN_SECRET)
    os.environ.setdefault("SUCI_UI_SESSION_SECRET", "dev-only-session-secret-0123456789abcdef")
    os.environ.setdefault("SUCI_UI_SECURE_COOKIE", "off")
    import uvicorn
    uvicorn.run("app.main:app", host="127.0.0.1", port=a.port)


if __name__ == "__main__":
    main()
