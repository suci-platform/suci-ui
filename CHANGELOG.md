<!-- Copyright (c) 2026 Ashutosh Sinha. All rights reserved. Sūci UI. Proprietary: see LICENSE. -->
# Changelog

## Unreleased

- **The Sūci shell, in Drishti Console's design language:** landing page (badge with a live dot, gradient headline, "Find it. Prove it.",
  an animated stage: documents → Call Number → signed Edition → graph → grounded answer with its receipt, Replay), stats strip, kicker /
  heading / lead sections, lifted cards, the Answer Receipt panel.
- **The themes are Drishti's, exactly** (the same 12 ids, names, order, colours and default, Terminal; seeded by tools/seed_themes.py), set before the first paint; switching grows the new
  theme as a circle from the button (View Transitions), cross-fades elsewhere, and is instant when motion is reduced. Key T: next theme.
- **Sign-in** (development users; Entra ID / OIDC in Sprint 2), HMAC-signed session cookie, safe redirects; sign-out.
- **Signed-in top bar:** Library, Dock, Graph, Compliance and Admin menus (keyboard: arrows, Escape), the Librarian box (/), the as-of
  date, the cluster member, the theme menu, the account menu. Keys dialog (?).
- Cluster-aware client (app/cluster.py): discovery, load spreading, failover, idempotent retries (ADR-022).


## 0.1.0.dev0 (Sprint 0, 2026-12-18)

- The skeleton: a FastAPI back-end-for-frontend that mounts Drishti Rachana's router (release tag v1.6.1) and serves a first Sutra,
  `reading-room`, painted by Drishti Elements. Tests cover health, the Sutra, the page and the Data Protocol.
