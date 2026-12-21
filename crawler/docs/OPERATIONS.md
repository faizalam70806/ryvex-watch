# Running a local pilot

Commands below use Python in the project virtual environment. Use `source .venv/bin/activate` on Linux or macOS and `.venv\Scripts\activate.bat` in Windows Command Prompt.

## Processes and state

`python -m app` starts FastAPI and one background thread, with one SQLite file in `var/watch.sqlite3`. The SQLite writer reserves its transaction before reading. For separate single-operator processes set the same database URL in each shell, run `python -m app.db.migrate` first, then `python -m app --web-only` and `python -m app.jobs.worker`. Use one migrator at a time. A database URL can contain secrets. Supply it through your environment, never inside source files or a shared command transcript.

The PostgreSQL driver is in requirements-dev.txt. Set `RYVEX_DATABASE_URL` to a local SQLAlchemy `postgresql+psycopg` URL for a dedicated database. The registry row serializes short writes. Fetches happen outside the transaction. This is a small pilot design with one origin, one global one-second request gate and 75-second leases. It has no Redis dependency. Only approved project names enter requests to the HTTPS PyPI Simple Index. Redirects are rejected. ETags revalidate cached observations. A lower serial, denied request or malformed response cannot turn into a match.

For the PostgreSQL member pilot use [different database roles](POSTGRES.md) for the web and worker processes. Run privileged commands in a short-lived owner process, for example `docker compose run --rm --no-deps migrate python -m app.ops suspend`. The scheduler can read status but cannot suspend or re-enable projects.

## Patrol recovery

The saved network sends the mission revision along with each scan. A revision conflict ends that patrol. Open the new revision to start again. A 503 with a Retry-After header tells the patrol how long to wait. If the error names a stopped project, investigate it before re-enabling checks. The server enforces both the project backoff and the shared registry delay even if a browser restarts. The patrol retries only on user action. The independent scheduler continues to service saved watches.

The 3D terminal normally receives server-sent events. If the stream closes permanently, the visible tab waits 15 seconds before asking for a batch. Browsers without EventSource go straight to polling. Each read of `GET /v1/missions/{id}/activity?revision=1&after=0` requires ownership and an active, matching revision. It returns up to 40 rows in increasing ID order and a `more` flag. The client resumes after its last ID, waits two seconds between backlog pages and 30 seconds between ordinary reads. These requests share the stream opening limit of 30 per minute per owner. Hiding the tab stops the fallback. Returning to it attempts a fresh stream. Clearing the terminal keeps the cursor.

The mission profile has a separate 60-second refresh. If live updates are unavailable it shows the latest 30 events returned with the page, so very busy periods may have gaps on this screen. The worker and its recorded history continue independently of either view.

## Operate

Open [Crawler status](http://127.0.0.1:8180/status) for the local queue, last responses and worker heartbeat. Visible status pages refresh every 15 seconds. Use the Auto button to pause or resume. If refresh fails, the page marks the connection unknown and keeps the last snapshot visible. Refresh manually without JavaScript.

The local activity chart covers 24 rolling one-hour intervals ending at the displayed check time. Select a column or use the previous and next controls. When a bar has keyboard focus, Left and Right move one interval, Home selects the oldest and End selects the newest. After refresh the selected position is relative to now. A failed check includes invalid metadata or a network failure even if an HTTP response was received. No observations in an interval can also mean no work was scheduled.

The last attempt can be newer than the last successful metadata check. Use the HTTP status and failure description together. The due count excludes active leases, suspended work and both registry and individual cooldowns. A due project still needs a running worker to claim it. The member edition omits package names and request volume. The public health endpoint distinguishes a connected database with an offline worker from a database connection failure. The latter returns 503.

On a Linux desktop with systemd and an installed virtual environment, `sh session.sh start` runs the single-operator app under the user manager. Check `sh session.sh status`, `journalctl --user -u ryvex-watch.service -n 30` and `python -m app.ops status`. Stop it with `sh session.sh stop` before switching launchers or restoring a backup. The transient unit restarts after a process failure. It has no login or boot trigger.

- `python -m app.ops status` prints worker heartbeat, source request counts for the last day, issue list, leased and due jobs. GET /health reports database and worker state. A running web process can have an offline worker.
- `python -m app.ops suspend` blocks new claims. An in-flight check may complete. `python -m app.ops resume` enables claims. Pausing one mission instead leaves all other shared demand active.
- Transient failures back off for 1, 5, 30 and 120 minutes, subject to Retry-After. Exhausted jobs require review. Use `python -m app.ops retry numpy` after correcting a transient failure. This respects the existing delay. Access denials and unavailable sources stay disabled for manual source-policy review.
- The live database contains private mission names and evidence. Keep the directory private. The pilot does not automatically delete history, encrypt the database or deliver external mail. Archive pauses a mission and retains its records. Restore returns it paused.

## Desktop login

The optional launcher starts the local SQLite operator service after graphical login on Linux desktops that support XDG autostart and a systemd user manager. It is off by default. Run these commands from the crawler directory after setting up the virtual environment. Use only one copy of the project per desktop account.

| Action | Command |
| --- | --- |
| Check whether the login entry exists | `sh session.sh login-status` |
| Enable for the next desktop login | `sh session.sh login-enable` |
| Disable future login starts | `sh session.sh login-disable` |
| Start or stop the current session | `sh session.sh start` or `sh session.sh stop` |

The per-user file lives under `$XDG_CONFIG_HOME/autostart/ryvex-watch.desktop` or the standard `~/.config/autostart` folder. It calls the same session launcher on port 8180. The login commands leave the current process alone. Check the desktop's startup settings if it blocks autostart. Remove the entry before moving the project. The tool refuses to replace another installation's launcher or remove an edited entry. Inspect conflicts manually.

Checks still require an awake, connected computer. The next worker session picks up overdue work. Login startup does not provide continuous hosting while you are signed out.

## Recovery drill

For the PostgreSQL beta, follow the [encrypted backup and offline recovery procedure](RECOVERY.md). It requires a dedicated offline destination. For a live service, retain the identity binding key separately from its data.

Run `python -m app.ops backup var/snapshot.sqlite3` while the SQLite app is running. Use a new private destination. Then `python -m app.ops restore var/snapshot.sqlite3 var/recovered.sqlite3`. Both steps refuse to overwrite existing files and check integrity and foreign keys. The copies omit sign-in codes and sessions, reset the heartbeat and release worker leases. Store encrypted off-machine copies separately if needed. Avoid copying a live SQLite file by itself because uncheckpointed data may be in its WAL.

Stop the original worker before promoting a recovery. Set `RYVEX_DATABASE_URL=sqlite:///var/recovered.sqlite3` from the crawler directory and start `python -m app --web-only`. Confirm mission history, evidence, revisions and next due times. Launch one worker with the same URL only after verification. Never run two copies of a restored schedule against the registry. For PostgreSQL use a separate database and the corresponding PostgreSQL dump and restore tools. The SQLite backup command refuses PostgreSQL. For a PostgreSQL custom-format dump, exclude credentials with `--exclude-table-data=public.credentials --exclude-table-data=public.login_flows --exclude-table-data=public.request_windows`. Restore only to a fresh destination with `pg_restore --exit-on-error --no-owner --no-acl`. On the PostgreSQL member pilot, restore under `ryvex_app` with all three application roles present and rerun `python -m app.db.migrate --web-policies` before serving requests. Reconcile deleted accounts and disabled identities against an independent record before enabling logins. Preserve the beta identity key separately. Before running a restored worker, check that its source queue is safe to resume and the previous instance is stopped.

Run `python verify_postgres.py --restore` with PostgreSQL 16 tools on PATH to rehearse this workflow using a new temporary Unix socket cluster. The test creates two disposable databases. It exports synthetic account and schedule data, excludes credentials, temporary login flows and rate windows, restores as the owner in a single transaction, reapplies grants and verifies visibility before and after minting a fresh test session. Reconcile changes made after the backup before any real recovery. The drill does not test remote storage or backup encryption.

## Test without contacting PyPI

```sh
python -m pip install -r requirements-dev.txt
python -m pytest -q
python -m unittest test_worker
python -m ruff check app tests
python -m app.replay --mail-file var/demo.eml
```

The standalone replay uses a temporary database, fake clock and synthetic responses. The optional mail file requires a fresh path and uses reserved .invalid addresses. No SMTP transport is involved. To check PostgreSQL too, set `RYVEX_TEST_DB` to a dedicated test URL without query options. Each test uses and then drops its own random schema. Never set it to a production database. The backup and offline replay exercises always use isolated SQLite files. Run `python verify_postgres.py --scale` to isolate the two simulated concurrency workloads. Run `python verify_postgres.py` for a full test with temporary roles, migrations and policies on a local PostgreSQL 16 installation.

## Local API

Use JSON with an Origin matching the browser URL for mutations. Retrieve GET /v1/missions, GET /v1/missions/{id}, GET /v1/me/inbox. POST /v1/previews or POST /v1/missions with the following body. Provide an Idempotency-Key for retries of the same creation request.

```json
{"name":"Data lab","target":"cp315-win_arm64","rules":{"numpy":">=2,<3","pyarrow":""},"cadence":21600}
```

POST /v1/missions/{id}/revisions adds the current integer revision to that payload. An outdated edit returns 409. POST /v1/missions/{id}/check, pause, resume, archive or restore to control monitoring. GET /v1/missions/{id}?rev=1 reads historical evidence. GET /v1/missions/{id}/events streams committed activity with an event cursor, reconnect support and a reset when the revision changes. API timestamps in the mission export are Unix seconds. It includes the latest 80 changes and 30 events for the selected revision. The database retains earlier records.

