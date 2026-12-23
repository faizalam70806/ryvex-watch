# PostgreSQL member pilot · v0.8

The regular Kestrel launcher uses SQLite. This guide covers the optional, separate PostgreSQL 16 pilot. Run it on a trusted host and keep the web listener on loopback. Do not give a participant a database login or access to the operator shell.

## Quick test without hosting

Install the development dependencies into the virtual environment. Run the following as an ordinary Linux or macOS user with PostgreSQL 16 server and client binaries on PATH.

```sh
python -m pip install -r requirements-dev.txt
python verify_postgres.py
```

The runner creates a temporary cluster beneath a private directory in /tmp, enables only a local Unix socket, runs the three bootstrap scripts and checks the migrated FastAPI factory. It runs pytest with disposable schemas and databases before stopping the cluster. It discards inherited PostgreSQL and Ryvex connection settings. The tests use synthetic registry replies and no live user data. The initial ryvex database requires SCRAM authentication for all three application roles. The other disposable fixtures use local socket trust. Run the [full staging rehearsal](STAGING.md) to include TLS on the HTTP side and the encrypted recovery test. Remote database TLS is outside the rehearsal. Avoid running this under a shared OS account.

## Local Compose installation

Revision 009 adds a nullable correction timestamp on notices and an operator-only corrections table. Before upgrading a populated installation, back it up and test a restore. [Rehearse the same version change](UPGRADE.md) on a disposable host first. Stop the prior services, keep the existing credentials and volume, run the new migration with both runtime policies and restart the matching web and worker versions. Neither runtime can read or edit the operator ledger. Existing answers and read times are retained. After a correction has been applied, rolling back only the schema would leave incompatible JSON in historical notices. Use a tested matching backup for rollback and account for later changes.

For fresh volumes follow the [pilot instructions](PILOT.md). PostgreSQL initializes four distinct credentials. The migration service receives the application owner password. The web and scheduler containers receive only their own runtime passwords. The database container needs all four for bootstrap. The web listener maps to [the pilot login](http://127.0.0.1:8182/login). The database has no published port.

For upgrades from v0.6, stop the web and worker services and rebuild with the same project and volume. Run the migration with both runtime policies before starting the new web server and worker. The previous grants do not cover the new inbox fields.

For an existing v0.3 through v0.5 Compose volume, back up the database and test restoring it first. Keep the same Compose project, existing admin and application credentials and database volume. Add a random `RYVEX_WORKER_PASSWORD`. For a v0.3 upgrade also provide a new `RYVEX_WEB_PASSWORD`. Initialization scripts only run automatically on an empty data directory. Stop writes and run the following from the updated crawler directory. The official database image runs the bootstrap as its local administrator.

```sh
docker compose config --quiet
docker compose stop web worker
docker compose up -d --wait db
# Only on v0.3 without ryvex_web
docker compose exec -T db psql -X -v ON_ERROR_STOP=1 -U postgres -d ryvex -1 -f /docker-entrypoint-initdb.d/20-web.sql
# On v0.3–v0.5 without ryvex_worker
docker compose exec -T db psql -X -v ON_ERROR_STOP=1 -U postgres -d ryvex -1 -f /docker-entrypoint-initdb.d/30-worker.sql
docker compose up --build -d
docker compose ps -a
docker compose exec worker python -m app.ops status
```

If the role already exists, verify its ownership, privileges and credentials with the administrator instead of rerunning CREATE ROLE. Changing environment variables alone does not rotate database passwords. Preserve the volume. On a failed migration leave the web and worker stopped and inspect the migration logs.

To run a privileged operator action in Compose, use `docker compose run --rm --no-deps migrate python -m app.pilot pending` or substitute the intended command after `migrate`. The worker uses the restricted scheduler role. Run the updated migration before starting either runtime process.

## Separate local processes

Use a dedicated database named `ryvex` with an administrator-owned public schema. As the administrator, supply `RYVEX_DB_PASSWORD`, `RYVEX_WORKER_PASSWORD` and `RYVEX_WEB_PASSWORD` privately to psql, then run `psql -X -v ON_ERROR_STOP=1 -1 -d ryvex -f init-pilot.sql -f init-web.sql -f init-worker.sql` once. Use a local password file with appropriate permissions or a private per-process credential. Avoid putting passwords in command arguments.

| Process | RYVEX_DATABASE_URL | Command |
| --- | --- | --- |
| Migrate first | `postgresql+psycopg://ryvex_app@127.0.0.1/ryvex` | `python -m app.db.migrate --web-policies` |
| One worker | `postgresql+psycopg://ryvex_worker@127.0.0.1/ryvex` | `python -m app.jobs.worker` |
| Operator | Same as migrator | `python -m app.pilot code lab-lead` |
| Member server | `postgresql+psycopg://ryvex_web@127.0.0.1/ryvex` | `python -m app --members --web-only --port 8182` |

Set each process's environment separately. Apply policies after every schema upgrade and restore. The policy installer replaces the named policies in a transaction. It expects the dedicated schema and pre-created roles. Do not run migrations with the web credentials.

## Access boundary

- PostgreSQL [row policies](https://www.postgresql.org/docs/16/ddl-rowsecurity.html) apply to the web role on 16 tables. The trusted scheduler reads mission rules across workspaces and writes shared observations, event records and notices. Its grants exclude identities, credentials, account handles, moderation and private profile data. A no-argument cleanup function can process the oldest confirmed deletion request. Active schedules and reviewed copies must be stopped first. The migration owner can access all workspaces and is used only for migration and operator commands.
- The web role cannot select the credential table. Each transaction binds a session digest using [transaction-local settings](https://www.postgresql.org/docs/16/functions-admin.html#FUNCTIONS-ADMIN-SET). The database looks up an unexpired session for every identity check. Sign-in exchanges a one-use code for a session. Revocation invalidates the next check, including the next stream poll. Treat digests as sensitive. Avoid SQL parameter logs.
- [Owner functions](https://www.postgresql.org/docs/16/sql-createfunction.html) use a fixed search path and qualified tables. They handle the code exchange, shared writer lock, withdrawal and schedule calculations. Member requests cannot choose an arbitrary workspace identifier as their identity.
- A listed monitor is a separate copy. Visitors can read its public progress and confirmed changes. The directory uses opt-in aliases, unresolved flag indicators and thresholded ranking. Private event streams, responses, inboxes and follows remain scoped to the participant.
- The web database role can read shared package observations, internal listing identifiers and scheduler metadata, and can update project due times. These are internal privileges. Never issue that credential to browsers. Startup checks catch several common configuration mistakes, including use of the owner role and disabled row security. They do not audit every grant or policy. Review grants and schema ownership after a restore.

This is a local integration environment. An optional [Google sign-in factory](BETA.md) is available for separate private staging. No public endpoint, background mail delivery or automated access review is enabled.
