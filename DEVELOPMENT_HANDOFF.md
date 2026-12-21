# Ryvex Watch development handoff

**Current milestone** — v0.17-rc1 hosted beta preparation. The last completed local release is v0.16 at `011775c`. The invitation-only beta has no live host or Google client. This checkpoint is for local testing. No deployment, paid services or invitations have been authorized.

## Resume in a fresh checkout

Start at the Git repository root. Check `git status -sb` and `git log -3 --oneline` before editing. The editable code lives in `crawler/`. The two historical ZIPs at the root are benchmark fixtures. Machine-specific notes, databases, service settings, keys, downloads and backups stay outside Git.

```sh
cd crawler
python3.12 -m venv .venv
. .venv/bin/activate
python -m pip install -r requirements-dev.txt
ruff check app tests *.py
ruff format --check app tests *.py
python verify_release.py
```

Use [staging prerequisites](crawler/docs/STAGING.md) to enable the PostgreSQL, proxy, browser and encrypted restore checks. Use a non-root Linux account with a personal temporary directory. Set `CHROMIUM` to an absolute path to a local sandboxed Chromium executable. From `crawler/` run the following.

```sh
python verify_release.py --staging --browser "$CHROMIUM"
```

The integration runner creates and stops a disposable PostgreSQL cluster. Some tests skip in a plain SQLite run. The browser provider and package responses are synthetic. Record actual counts and remaining limits in the [verification log](crawler/docs/VERIFICATION.md). An offline pass cannot validate Google consent or public reachability.

## Candidate test result

On 21 December 2026 the clean candidate ZIP matched 163 source files and 66 relative documentation links. All seven original worker tests passed. The SQLite run passed 160 tests with 33 opt-in skips. Full staging passed all 193 tests with PostgreSQL, Nginx, Chromium and encrypted recovery. Three separate synthetic scaling checks passed, including the 1,000-follower case. The [VM notes](crawler/docs/VERIFICATION.md) cover the secret change and reboot. The local archive SHA-256 was `69be2a2d7bef99c1b04ca5cd1bcc800a445125c629b5f49822cee9a0d75c3aee` under Python 3.12 on Linux.

## Product and boundaries

Kestrel monitors public PyPI wheel metadata for Windows Python upgrades. Users choose packages that need to work together, inspect why files match or fail, and receive confirmed changes. A file match still needs a real build test. See [product research](PLANS.md), [crawler design](Ask-a-crawler.md) and [the operating guide](crawler/README.md). Keep the Three.js patrol optional and make decisions available from ordinary pages. Label every simulation.

| Area | Start here |
| --- | --- |
| Scheduling, leases and retries | `crawler/app/jobs/worker.py`, `crawler/app/sources/pypi.py` |
| Catalog, private missions, reviewed copies and notices | `crawler/app/domain/` |
| FastAPI, templates and static browser code | `crawler/app/web/` |
| Original network demo | `crawler/src/` and `crawler/build.py`. Rebuild generated `Kestrel.html` after source changes. |
| Database | `crawler/app/db/`, Alembic revision 008, [role setup](crawler/docs/POSTGRES.md) |
| Operator controls | `crawler/app/pilot.py`, `crawler/hosted.py`, [beta guide](crawler/docs/HOSTED.md) |
| Recovery | [PostgreSQL restore](crawler/docs/RECOVERY.md) and [desktop operations](crawler/docs/OPERATIONS.md) |

The trusted desktop service uses loopback port 8180 and real local SQLite records. Do not point staging at it. The code-based member pilot is separate from the Google beta. The latter uses a dedicated PostgreSQL volume, restricted web and scheduler logins, a one-shot migration service and Nginx in front of loopback port 8182. Never mix the pilot and beta Compose projects or use an owner connection for HTTP.

## Next decisions

1. Review the [candidate changes](CHANGELOG.md). Confirm the owner's deployment decision before any external work. The candidate passed the disconnected Docker build, secret change and reboot. Read the [candidate verification notes](crawler/docs/VERIFICATION.md) before repeating those tests. Preserve the Google identity binding key, existing workspaces and database credentials.
2. When the owner authorizes hosting, use the [host checklist](crawler/docs/HOSTED.md). Verify DNS, TLS renewal, tester access restrictions, a real Google sign-in and return, revocation and a recovery drill on a separate host. Keep access restricted until the checks pass. Never request secrets in chat.
3. For v0.18, validate a small invited cohort before adding new crawler sources. Test one private mission, reviewed publication, follow, notification and follow-up decision. See [pilot measurement rules](crawler/docs/VALIDATION.md). Synthetic runs do not count as adoption.

At each tested checkpoint update this file and the changelog, inspect the staged diff for private data, and verify the remote branch after an authorized push. If a change is in progress, leave the next reproducible command and blocker here.
