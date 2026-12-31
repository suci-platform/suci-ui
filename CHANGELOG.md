<!-- Copyright (c) 2026 Ashutosh Sinha. All rights reserved. Sūci UI. Proprietary: see LICENSE. -->
# Changelog

## Sprint 18: the demo mark and the tour

- **Demo data.** Under the server's demo mark every page says so, the sign-in page lists the demo people, and every export or download carries `X-Suci-Data` and a file name that starts with `demo-data-`; the signed bytes are untouched.
- **The tour (`/tour`).** Twelve stops, each linked to its screen.

## Sprint 17: walls, break-glass, records, privacy and review screens

- **Walls (`/governance/walls`) and crossings (`/governance/walls/crossings`).** Walls, their nodes and insiders, proposals to loosen and changes that tighten at once; crossings of one's own, the unreviewed ones, their review and sealed reason.
- **Break-glass (`/governance/break-glass`).** Ask, close, the unreviewed grants, what was read under one and its review. A banner says when the reader is under break-glass or a crossing, and until when.
- **Legal holds (`/governance/holds`).** Matters, what they hold, custodians, release; everyone's own hold notices.
- **Retention, disposition and certificates.** Schedules, bindings and events; items and their three steps; a certificate, downloadable for `suci-admin certificate verify`.
- **Privacy (`/governance/privacy`).** DSAR cases and hits, the one-document review task, erasures. Words are read only on the Edition's own page.
- **Review workflows (`/governance/workflows`).** Built from the contract: the server's paths are guesses, all in `app/core/workflow_paths.py`.
- **Tasks** show the new kinds and lead to their screens; an approver can read a sealed break-glass or crossing reason from its change.

## Sprint 16: Semantic Diff and Impact Ripple screens

- **Compare Editions (`/diff`; from a Volume in the Stacks, and from a chosen time to now).** Numbers, then statements, then text, old beside new; changes made only by the reading are apart; coarse and too large comparisons say so; one still being worked out offers "Check again".
- **Tasks (`/tasks`, in the account menu).** The server's tasks by state, one task with what changed, and closing it with one sentence; a pin task says it is for the Shelf's editors. Stale-answer notices show as NEW and are then marked seen.
- **An Edition's "Affected documents you can read"**, with no totals; the ripple run page (`/ripples/{card}`) for `ripple.oversee`; a Volume's owner (`/volumes/{id}/owner`).

## Sprint 15: hosted embedding screens

- **Search models (`/admin/search/models`).** The models with where each one's texts go, coverage, passages kept inside and tokens left; propose a model, propose a switch, and drop an old model's vectors after a confirm page. A second person approves on Admin > Approvals.
- **Embedding policies (`/admin/embed-policies`).** The policy in force at a node and a change to it: widening is proposed, narrowing applies at once. A node you cannot see is the "Nothing here" page.
- **Search status (`/status`).** The embedder's path and residency for everyone signed in; those who manage models also see the details, where the server offers them.

## Sprint 14: Reading Rooms and the Time Machine

- **Reading Rooms (`/rooms`, `/rooms/{shelfId}`).** A Shelf or Study Table as three panes: its members, the graph explorer (from a chosen member's Edition graph) and the Librarian. The Librarian's answer is plain text with the console's own citation links; a server without it (404 or 501) has no Librarian pane. What a person may not see is the "Nothing here" page.
- **Time Machine (`/time-machine` and a scrubber on Stacks, search, graph, Shelves and rooms).** The pair (valid at, known at) travels in the URL, with an "As of" banner; the slider sends on release; a Volume's scrubber shows the server's marks.
- **Editions (`/editions/{card}`).** Opened through the server's read door, text only, with a cited quote marked.

## Sprint 13: Shelves

- **Shelves (`/shelves`).** A grid of the Shelves and Study Tables you may see; a Shelf's members a page at a time, optionally as of a time; hand-picked members (add, exclude, pin, remove) and name, description and expiry for editors; a rule editor with Validate and Preview; shares, re-home and publish proposals, and retiring. "Add to Study Table" on Stacks rows. Nothing is counted; what a person may not see is the "Nothing here" page.
- **Shelf changes in Approvals.** A `shelf.share`, `shelf.rehome` or `shelf.publish` change also says in words what is shared or moved.
- **Graph query on a Shelf.** A Shelf's Graph tab opens the query page with the Shelf as its `shelf` field.

## Sprint 12: change feed, Library Exam and model cards

- **Change feed (`/feed`).** Start following, optionally under a node and for chosen kinds; changes are drawn newest first, "Load more" asks for what follows the server's cursor, and "Stop following" closes the feed. Nothing is counted.
- **Library Exam (`/library-exam`, read-only).** Model cards with their history and linked exam runs, a run's detail and its signed report. What a person may not see is the "Nothing here" page.
- **Model cards in Approvals.** A `model.card.approve` or `model.card.retire` change also shows the card and the exam runs that tested it.

## Sprint 11: search and the Access explorer

- **Search (`/search`).** A query box with optional `under` and as-of times (valid at, known at), sent with a session-bound token. Results are grouped by Edition in the order the server gives, each passage with its heading, its snippet with the matched words marked, and a link to the Edition's Volume in the Stacks. The server's offsets (UTF-16 units) are cut safely and every piece of text is escaped, so a hostile snippet, heading or title stays text. When the server gives lane ranks, they are shown in plain words; a truncated answer says "More may match: refine your search"; an empty answer says only that nothing you may read matches. The server's sentences (404, 429 and the rest) are shown as they are.
- **Access explorer (`/admin/access`).** Three questions: why, who and what, each with as-of times. Chains are drawn as readable sentences (direct, group path or role; window, purpose, granted by); `who` expands a group to its members. Beside them, for those who manage search at a node: whether search is on, turning it off (the page says plainly that this deletes the passages there, and asks for a reason and a tick), and proposing to turn it on again (a second person approves it on the changes page). Both pages are now live in the sitemap; the fake server has the search, indexing and access endpoints.

## Unreleased: a thin console, shaped like drishti-console

- **Drishti Rachana 1.10.0 and Drishti Elements 4.2.0** (from 1.6.1 and 4.x). The tag in `pyproject.toml` and `uv.lock` move to v1.10.0; the page loads the Elements pack from `vendor/drishti-elements/4.2.0/` through the package's own router, so no template changed. Language level 1.8 is compatible: the Sutra, the Data Protocol tables and every existing test needed no change. The twelve themes are unchanged in Elements 4.2.0 (only a comment in the token sheet moved), so the mirrored sheet stays as it was and only its source label now says 4.2.0. One new test checks that the painted page asks for the 4.2.0 folder and that it is served.

- **Graph (`/graph`, Sprint 9).** A SPARQL text area (at most 32 KiB, with a session-bound token) with examples, optional `under` (chosen through the Stacks browse), graphs editions/domain/all, limit, valid at and known at. Results are drawn from the server's W3C JSON: IRIs link to the node page, literals are escaped with language or datatype shown small, ASK shows yes or no, and a `truncated` answer gets a plain note. The server's one-sentence errors (parse error, unsupported operator, the fixed failure sentence with its query id, 404 under, 429 too many queries) are shown as they are. No timing is shown. **Node page** (`/graph/node?iri=`): labels, types, out and in edges with paging. **Knowledge graphs** (`/graph/kgs`). No canvas (S10).
- **Approvals (`/admin/approvals`, Sprint 9).** Waiting and Mine tabs; a change page with summary, kind, proposer, subject, scope, expiry and the before/after diff as escaped text; Approve (optional note), Reject (reason of at least 10 characters) and Withdraw appear only where the server's `you` flags allow, each through a confirm page; 409 STALE and other refusals are shown as the server's sentence. The fake server has the graph and admin-changes endpoints. Menu entries come from the server's sitemap.
- **Hold Shelf (`/holdshelf`).** Choose a node, see the holds under it (Edition, Volume, reason, violations, held time, bindings used), open one to read its SHACL report (escaped Turtle, never HTML), report SHA-256 and bindings. Revalidate, Release and Withdraw appear only when the server's `you` flags allow; Release and Withdraw ask for a reason of at least 10 characters and go through a confirm page; the server's one-sentence refusals (403, 404) are shown as they are. The fake server has the five Hold Shelf endpoints.
- **Sūci Server does the work; the console draws.** Sign-in is verified by the server (`POST /api/v1/auth/login` with the console's
  service token); the server opens and keeps the session (any console serves any user; sign-out or deactivation ends it everywhere);
  menus and Home tiles come from `GET /api/v1/shell`, each item already decided by the person's powers. No users, menus or sample
  data live in the console any more.
- Drishti-console's layout and names: `app/core/` (`config.py`, `backend.py` `BackendClient`/`BackendError`, `auth.py`
  `Auth`/`Identity`/`mint_token`, `shell_model.py`, `themes.py`, `cluster.py`, `app.py` `create_app`), `app/routes/`
  (`auth_routes.py`, `home_routes.py`, `common.py`), `run_suci_web.py` (development run, port 19480).
- Settings from the environment: `SUCI_SERVERS`, `SUCI_TOKEN_SECRET` (the server's `suci.auth.token-secret`),
  `SUCI_SESSION_SECRET`, `SUCI_CONSOLE_AUTH`, `SUCI_SECURE_COOKIE`, `SUCI_CONSOLE_ZONE`, `SUCI_PROFILE`.
- **Every link leads somewhere.** Pages the server marks planned are greyed in the menus and on Home with the sprint that builds them;
  opening one explains what it will do. **My account** shows your roles and what you can do. Any other path is a proper "Nothing here"
  page (404), never a bare error.
- **Sign in with your organisation** (Entra ID, Okta, Ping): the button shows when Sūci Server offers it (`/login/oidc`, then the
  provider, then `/login/oidc/callback`). The server checks everything; the console keeps the state in a signed cookie so only the
  browser that started a sign-in can finish it, and never sends anyone to another site afterwards.
- The development administrator is `suci-dev-admin` / `suci-dev-admin123`.
- **Container image** (`Dockerfile`): `python:3.13-slim`, dependencies from `uv.lock`; settings from `--settings` or `SUCI_*`.
- The top bar says "1 server", not "1 servers".
- **Graph > Ontologies** (`app/routes/ontologies_routes.py`, Sprint 7), drawn from Sūci Server's answers:
  - the list of ontologies and their Editions, newest first; **Publish** (upload `bundle.json`, up to 8 MiB) only where the server says
    `you.publish`, and the server's own sentence on a 400, 409 or 413;
  - an **Edition** page: metadata, SHA-256s, signature algorithms and whether they verified, and the OWL and SHACL Turtle in a
    scrollable block (escaped, no highlighting);
  - **bindings on a node**: pick the node through the Stacks browse, see direct, inherited (with where from) and effective bindings;
    **Bind** and **Unbind** appear only with `you.bind`, and each shows the server's impact preview first (what it replaces, how many
    nodes, Volumes and Editions change, which nodes below keep their own binding) before Confirm.
- **Admin > Directory, Roles and Audit log** (`app/routes/admin_routes.py`), drawn from Sūci Server's answers:
  - **Directory**: walk the hierarchy by Call Number; each node shows its editions, the latest one's window now (live, scheduled,
    expired but kept), protection and classification, and never what a document says.
  - **Roles**: one screen answers who holds what at a node and why: held here, inherited from above (and from where), held further down.
    Grant a role (node roles where you hold role.assign; platform roles only with role.manage over the installation), end one, and approve
    requests waiting for a second person (hidden for their proposer and their receiver). Each role's permissions are shown.
  - **Audit log**: everything, or only the privileged reads (content reached through system-admin), flagged.
  - Every form carries a token bound to the session (`Auth.csrf`); a form without it is refused.
- **Settings managed as drishti-console's** (`config/application.yaml`, `app/core/config.py`, `app/core/settings_ini.py`): application.yaml
  < `application.local.yaml` (git-ignored) < **Admin override rows** (the server's `console.*` rows, read at start) < the `console.*` keys
  of the server's settings files (`--settings /abs/base.ini,/abs/secrets.ini`) and the shared `suci.profile` < environment
  (`SUCI_CONSOLE__A__B`) < arguments (`--a.b=v`). `<key>_file` twins for secrets; every value knows its origin; secrets shown as ••••;
  the production profile refuses sign-in off, an insecure cookie or no named server. `run_suci_web.py --settings ...` (or `--dev`).
- Tests answer for Sūci Server with `tests/fake_server.py` (httpx MockTransport, real token checks); checked end to end against the real
  Spring Boot server on PostgreSQL.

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
