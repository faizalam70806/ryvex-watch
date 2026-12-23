# Architecture at v0.18-local

Paths below are relative to [crawler](../crawler/). This describes the implementation. [Original plans](../PLANS.md) contain alternatives.

## Runtime

- Python 3.12 reference environment, 3.11+ per README. Pinned FastAPI 0.168.3, Uvicorn 0.58.0, Jinja2 3.1.6, SQLAlchemy 2.0.59, Alembic 1.20.1, httpx 0.28.1, packaging 26.4. PostgreSQL extras include psycopg 3.3.10, PyJWT 2.15.1 and cryptography 51.0.1. See [base](../crawler/requirements.txt), [PG](../crawler/requirements-pg.txt) and [dev pins](../crawler/requirements-dev.txt). Docker uses Python 3.12-slim and PostgreSQL 16.
- Browser → FastAPI routes in `app/web/server.py` → scoped domain functions and SQLAlchemy sessions → SQLite or PostgreSQL. Jinja templates, static CSS/JS and local fonts. Bundled Three.js r128, network assets and standalone demo sources in `src/` and `vendor/`. Rebuild generated `Kestrel.html` via `build.py`. The live worker is `app/jobs/worker.py`, separate from the original root-level `worker.py` inside crawler.
- Desktop loopback 8180 combines a trusted workspace with background polling. Default SQLite is `var/watch.sqlite3`. Desktop is single operator. Multi-user Compose separates db, migrate, web and worker. Pilot and beta use separate projects, secrets and volumes. Beta overlays `compose.beta.yaml` on `compose.yaml`, with Nginx HTTPS in front of loopback 8182. See [hosted](../crawler/docs/HOSTED.md), [policies](../crawler/docs/POSTGRES.md) and [backup](../crawler/docs/RECOVERY.md).

## Data flow and persistence

[Models](../crawler/app/db/models.py) and [migrations](../crawler/migrations/versions/) are authoritative. Schema head 009.

| Tables | Relationships and responsibilities |
| --- | --- |
| workspaces, members, identities | Workspace is the tenant. Member handle maps to workspace, optional public alias and verification. Beta identity links a provider-derived subject and disabled flag. Local and gallery are special workspaces. |
| credentials, login_flows, erasures, request_windows | Expiring codes, invites and sessions, transient provider state, deletion requests and request limits. See `domain/members.py`, `domain/accounts.py`, `web/oidc.py` under app. |
| registry, projects, observations | Registry health and source-wide limits, per-project scheduling, lease, cached metadata and latest observation, shared check history. |
| missions, revisions, requirements | Owner → named mission → immutable rule versions keyed by ordinal → project requirements with observed, pending and confirmed state. Lifecycle and scheduling fields can change. |
| changes, events | Evidence transitions by revision, project and observation, plus ordered activity entries by revision. |
| publications, follows, feedback | Curator submits a snapshot. Approval creates an independent gallery mission. Follow is unique per listing and workspace, with mute state. Feedback is per confirmed change and voter. |
| notices, corrections | Unique owner and delivery key, grouped JSON item references, timestamps and optional decision. Operator-only correction per listing references a change and holds reason and counts. Curator purge removes related public items and the ledger entry. |

1. `app/domain/catalog.py` bounds package names, version rules, four runtime/CPU targets and 6/12/24-hour schedules. `missions.py` versions edits, shares project work and gates manual checks.
2. `app/db/session.py` serializes writes via SQLite BEGIN IMMEDIATE or a PostgreSQL registry lock, including the restricted web lock function. Worker claims a due project under a 75-second lease, performs source I/O outside the writer transaction and validates completion ownership. Backoff, cooldown, retry and stale-result handling live in `app/jobs/worker.py`.
3. `app/sources/pypi.py` uses the PyPI Simple API, conditional requests, normalization and bounded metadata. No package execution. `app/domain/evaluate.py` checks stable releases, Python requirements and wheel tags. A baseline is silent. A changed match requires a second success after at least 30 minutes, normal loss at least 24 hours. Fully withdrawn files have a separate immediate path. Errors and stale observations cannot establish readiness.
4. `missions.finalize` waits for current sibling evidence, then batches deliveries by observation, kind and target per owner. Unmuted subscribers share the check. `web/mailbox.py` loads historical evidence in batches. `domain/outcomes.py` handles private decisions and eligibility. `domain/trust.py` handles public feedback. `domain/corrections.py` applies reviewed withdrawals and notices atomically.

## HTTP and permissions

Route families below omit some parameters. Check decorators for exact verbs and response types.

- `/`, `/missions`, `/missions/new`, detail, edit, compare, report and actions. JSON via `/v1/previews`, `/v1/missions`, individual revisions, compare, events and activity. Server-sent activity with polling fallback. `/api/scan/{name}/{target}` is bounded by app rules. `web/views.py` and `web/answers.py` project cached facts.
- `/inbox`, `/v1/me/inbox` and POST read, unread or decision. Filters, cursor and private alert links in [validation](../crawler/docs/VALIDATION.md). `/discover`, `/watch/{key}`, actions and feedback, `/share/{key}`, `/sharing` and withdrawal in `web/pilot.py`. Terminal moderation and enrollment via `python -m app.pilot`.
- `/login`, `/logout`, beta `/auth/start` and `/auth/callback`. Code pilot and invitation-only Google OIDC are distinct. Account sessions, export and deletion in `web/account.py`. Protect owner checks, cookies, Host/Origin validation, rate limits, no-store responses and row policies. SQLite relies on application checks. PostgreSQL separates ryvex_app, ryvex_web and ryvex_worker via `app/db/*access.sql`. Never serve HTTP with the owner role.
- `/health`, `/status`, `/privacy`. `/demo`, `/replay` and `/replay/community` provide labeled simulations. `app/ops.py`, `app/recovery.py` and `app/reconcile.py` cover operations and recovery.

## Configuration names only

- Store and Compose: `RYVEX_DATABASE_URL`, `RYVEX_ADMIN_PASSWORD`, `RYVEX_DB_PASSWORD`, `RYVEX_WEB_PASSWORD`, `RYVEX_WORKER_PASSWORD`, `PGPASSWORD`, `POSTGRES_PASSWORD`.
- Beta: `RYVEX_ORIGIN`, `RYVEX_GOOGLE_CLIENT_ID`, `RYVEX_GOOGLE_CLIENT_SECRET`, `RYVEX_IDENTITY_KEY`. Preserve the binding key on rotation. Inspect `hosted.py` and `app/beta_settings.py`.
- Backup and offline procedures: `RYVEX_BACKUP_RECIPIENT`, `RYVEX_RECIPIENT`, `RYVEX_ENCRYPTED_ARCHIVE`, `RYVEX_RECOVERY_IDENTITY`, `RYVEX_OFFLINE`, `RYVEX_RECORD`. Follow the specific runbook.
- Disposable tests: `RYVEX_TEST_DB`, `RYVEX_TEST_ADMIN_DB`, `RYVEX_EDGE_TEST`, `RYVEX_TEST_BROWSER`, `PGHOST`. Prefer the runners that provision these.

**Proposed only:** Redis, Next.js, WebSockets, AI inference, distributed fetch fleets, outbound mail and additional source adapters are not required for the current deployment. Revisit only against measured demand.
