# Ryvex Watch · Kestrel

A local crawler for Python teams deciding when to retry a Windows upgrade. Choose the packages that must ship together. Kestrel checks PyPI's public file metadata and saves the exact reason each requirement matched or failed. The animation is optional.

## Run it

Use CPython 3.11 or later with venv and pip. Development and checks used Python 3.12 on Linux. In this directory run `sh start.sh` on macOS or Linux, or `start.cmd` on Windows. The first run installs the dependencies into `.venv`. Open [the network](http://127.0.0.1:8180/) or [your missions](http://127.0.0.1:8180/missions) on this computer. Use the numeric address. The app checks the Host and Origin headers.

**With the foreground launcher, keep the terminal open for scheduled checks.** Closing the browser stops the animated patrol. The Python process keeps checking saved missions until you press Ctrl+C, suspend the worker or shut down the computer. Missed work resumes at startup. Returning to the project with dependencies installed only needs `.venv/bin/python -m app` or `.venv\Scripts\python.exe -m app`. Add `--port 8181` if 8180 is in use.

On Linux with systemd, after the first installation, stop the foreground app and use `sh session.sh start`. This runs your local SQLite patrol in a transient user service. You can close the terminal. Use `sh session.sh status` to check it and `sh session.sh stop` to end it. Desktop login startup is optional and off by default. See [the login controls](docs/OPERATIONS.md#desktop-login). The computer must be awake for scheduled checks. The session launcher always uses the default local database on port 8180.

This edition assumes one trusted local operator. Anyone who can use the local service can see that workspace. Keep it on loopback and do not use a network tunnel or forward the port. No cloud account, mail provider, API key or AI call is required.

Open [Crawler status](http://127.0.0.1:8180/status) to inspect the worker heartbeat, 24-hour activity and local project queue. Refresh runs every 15 seconds while this page is visible. Select an hour or use the arrow buttons for details. Read [Data use](http://127.0.0.1:8180/privacy) for storage and sharing details.

## First patrol

1. Open [the four-package starter](http://127.0.0.1:8180/missions/new?project=numpy,pandas,duckdb,pyarrow). Name the mission, choose a runtime, and optionally set an exact version such as `==2.0.1` or limits such as `>=2,<3`. Preview only reads cached metadata. Save to start a check.
2. Open the first blocker. Compare the selected version, rejected files, PyPI serial and check time with the linked PyPI file list. Times are UTC. Use **Export JSON** for the current evidence and recent activity. Open a previous revision using the history selector.
3. Choose **Compare targets** to see all four Windows and Python combinations using the same observation per package. Copy the rules to a new target without editing the original. Choose **Open network**. Watch the animated Kestrel visit just those packages or click a node. Drag to orbit, scroll to zoom, use the four corners for an overview. Space pauses playback and R restarts. Playback speed never changes the scheduler.
4. The inbox starts empty. [Run an isolated example](http://127.0.0.1:8180/replay) to see a late upload, an outage and a confirmed change without adding test data to the workspace.

Expand **Evidence** on an alert to compare the two recorded results. Filter unread items, unanswered alerts or corrections. Try [a shared watch offline](docs/CORRECTIONS.md) to see an operator review, a follow and an inbox correction without a real account.

Use [Ask Kestrel](docs/QUESTIONS.md) inside a saved mission to inspect blockers, confirmed changes and alternative targets. Start the interactive patrol at a blocker or review a separate watch for that release.

### When a scan fails

A red node is excluded from matches and gaps. When the patrol ends, **Retry** revisits only the failed nodes currently eligible. The other results and the terminal stay in place. **Details** opens a waiting or stopped node when none are eligible. The node card shows the worker’s next permitted retry time when available. A manual review requires an operator. The circular arrow and R still restart the full patrol.

A saved patrol is tied to the revision it opened. Editing the rules in another tab returns the old patrol to the mission. The terminal uses **Linked** for an open stream and **Polling** for periodic reads. The animation and counts describe this patrol. Open the mission page for the latest confirmed evidence and alerts.

## What each result means

- The approved catalog contains 24 projects. Four targets cover standard CPython 3.14.0 and 3.15.0 on Windows x64 and ARM64. Explicitly list native runtime packages as well as wrappers.
- The evaluator selects the highest stable, non-yanked in-range version. A source-only latest version remains a blocker. Matching uses wheel tags and the declared Python requirement. No package archive is downloaded, imported or executed. Dependencies, build success, security and runtime behavior need separate checks.
- A new mission or changed rule, target, package list or cadence sets a new baseline. A name change preserves the revision. Initial matches create no notices.
- A new match needs a second successful observation at least 30 minutes later. A newly missing match needs at least 24 hours and two successes. Fully withdrawn in-range releases are reported separately. Unknown evidence, errors, stale checks and provisional changes block an all-clear. Two missed normal intervals make evidence stale.
- The inbox groups confirmed regressions and final unblock notifications by workspace, observation, event kind and target. The network displays individual observations immediately. The saved mission shows the stricter confirmed state.
- Shared CPU and platform rules reuse one project fetch. A faster subscriber may bring the next check forward. Manual checks reuse good observations for ten minutes. The network's web strands are decorative. Each labeled node represents a package.

## Take the results with you

On the **Compare targets** page, **Offline report** downloads an HTML file that works without the server. It includes project names, version rules, selected and excluded files, PyPI links, serial numbers and observation times. It omits your account, private mission title, mission ID and activity. Review the package list before sharing it. **Export JSON** is a separate, private export and includes mission identifiers.

## Engineering

Run `python verify_release.py` from an activated development environment to build a disposable ZIP, check its contents and relative documentation links, rebuild the demo, migrate an empty SQLite database and run the portable tests. For the full [staging check](docs/STAGING.md), use `python verify_release.py --staging --browser /absolute/path/to/chromium`. Add `--archive /absolute/path/to/release.zip` to check an existing ZIP against this checkout.

v0.14 batches confirmed changes and inbox delivery within the existing worker transaction. See [the measurements and limitations](docs/VERIFICATION.md). Run `python verify_postgres.py --scale` to repeat the smaller synthetic regression tests.

Run `python staging.py check` for the Compose merge and configuration checks without starting containers. Use `python verify_postgres.py --staging` for the full private rehearsal. Add `--browser /absolute/path/to/chromium` with Playwright for a three-profile beta test. Run `python check_host.py "$RYVEX_ORIGIN"` on a running Docker host. See [Staging](docs/STAGING.md) for dependencies and [Recovery](docs/RECOVERY.md) for encrypted backup handling.

For an isolated beta rehearsal, follow [the offline Docker build and loopback HTTPS checks](docs/STAGING.md). Use [the container export procedure](docs/RECOVERY.md) with `backup_container.py` to encrypt a PostgreSQL backup without publishing the database port. The [verification log](docs/VERIFICATION.md) records the tested versions and limits. Before changing a populated installation, read [the upgrade rehearsal](docs/UPGRADE.md).

On a development machine with PostgreSQL 16 binaries on PATH and development dependencies installed, run `python verify_postgres.py`. Use `--restore` for only the disposable recovery exercise or `--scale` for the simulated scheduling workloads. No cloud services or real sign-in credentials are needed.

- [Measure confirmed decisions and understand the pilot thresholds](docs/VALIDATION.md)
- [Prepare a beta host, configure Google and check invitations](docs/HOSTED.md)
- [Accounts, session controls and separate Google sign-in staging](docs/BETA.md)
- [Optional multi-user pilot, review queue, follows and operator controls](docs/PILOT.md)
- [PostgreSQL web role, migrations and disposable access tests](docs/POSTGRES.md)
- [Operating and recovering the worker](docs/OPERATIONS.md)
- [Verification log and known limits](docs/VERIFICATION.md)
- [Architecture checkpoints](docs/BUILD.md)
- [Day 1 reference](docs/DAY-1-README.md). Use `start-day1.sh` or `start-day1.cmd` for the original loopback worker on port 8178. Its independent cache is left intact.
- Open **Kestrel.html** directly for the labeled offline snapshot. Run `python build.py` after editing `src/`. Keep `../pypi-sample.csv` beside the crawler folder. Run `python bundle.py destination.zip` with a new filename to package the portable source and built demo. Local workspaces and environments are excluded.

