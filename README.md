---
# Copyright (c) 2026 Ashutosh Sinha. All rights reserved. Sūci UI. Proprietary: see LICENSE.
product: Sūci UI
summary: The Sūci user interface. A FastAPI back-end-for-frontend serving Rachana Sutras, painted by Drishti Elements.
python: ">=3.12 (uv)"
depends-on: [Drishti Rachana v1.10.0 (and through it Drishti Elements 4.2.0), Sūci Server]
status: Sprint 0 skeleton
licence: proprietary (LICENSE)
---

<p align="center"><picture><source media="(prefers-color-scheme: dark)" srcset="brand/suci_ui-logo.svg"><img src="brand/suci_ui-logo-light.svg" alt="Sūci UI" width="330"></picture></p>

# Sūci UI

The user interface of the [Sūci platform](https://github.com/suci-platform).

- **FastAPI is a back-end-for-frontend only.** It handles OIDC sessions, serves the screens, and proxies the Rachana Data Protocol to
  [Sūci Server](https://github.com/suci-platform/suci-server). No business logic and no access decision lives in Python.
- **Every screen is a Rachana Sutra** (YAML, in `sutras/`). It is compiled to a ViewModel and painted by **Drishti Elements**.
- The look and feel come from **Drishti Rachana** and **Drishti Elements**. They are used from their release tag, never copied. Sūci adds
  its logo and amber accent.

The screens (Stacks, Shelves, Reading Room, Dock, Diff, Hold Shelf, Exam Room and others) are listed in the
[product document](https://github.com/suci-platform/suci-docs/blob/main/product/Suci_Product_Document.md), section 8.7.

## The shell

The console is shaped like drishti-console and is as thin: `app/core/` (settings, the Sūci Server client, sign-in, the shell model,
themes, the cluster-aware client, the app factory) and `app/routes/` (one module per area), with `app/web/` holding the templates, CSS
and JS in Drishti Console's design language and exactly Drishti's 12 themes. Sūci Server verifies sign-ins, keeps sessions and decides
every menu and tile (`GET /api/v1/shell`); the console only draws. Single sign-on (Entra ID / OIDC) follows the same path.

## Run

```bash
uv sync --extra test
uv run uvicorn app.main:app --reload       # http://127.0.0.1:8000/suci/page/reading-room
uv run pytest
```

## Status

Sprint 0 is a skeleton. It has one Sutra, sample rows and tests. OIDC and the proxy to Sūci Server arrive in Release 1.

## Licence

Proprietary. All rights reserved. See [LICENSE](LICENSE).

## Run it (development)

1. Start Sūci Server (port 19490) with a settings file, e.g. `java -Dsuci.settings.file=/abs/dev.ini,/abs/secrets.ini -jar suci-app.jar`
   (examples in `suci-server/config/settings.examples`). Its first start creates **`suci-dev-admin` / `suci-dev-admin123`**.
2. `python run_suci_web.py --settings /abs/dev.ini,/abs/secrets.ini` (port 19480): the console reads its `console.*` keys from the same
   files. Sign in as `suci-dev-admin`.

Settings are layered exactly as the server's (and Drishti's): see `config/application.yaml` and `suci-server/docs/CONFIGURATION.md`.
The console is thin, as drishti-console is: Sūci Server verifies sign-ins, keeps sessions and decides every menu; the console draws.
