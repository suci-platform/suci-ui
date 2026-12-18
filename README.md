---
# Copyright (c) 2026 Ashutosh Sinha. All rights reserved. Sūci UI. Proprietary: see LICENSE.
product: Sūci UI
summary: The Sūci user interface. A FastAPI back-end-for-frontend serving Rachana Sutras, painted by Drishti Elements.
python: ">=3.12 (uv)"
depends-on: [Drishti Rachana v1.6.1 (and through it Drishti Elements), Sūci Server]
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

Landing page, sign-in, themes and the signed-in top bar live in `app/shell.py` and `app/web/` (templates, CSS, JS), in Drishti
Console's design language with Sūci's own palettes. Development users: `SUCI_UI_USERS="name:password:role,..."` (default `demo:demo:Reader`);
`SUCI_UI_SECRET` signs the session cookie. Entra ID / OIDC arrives in Sprint 2.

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
