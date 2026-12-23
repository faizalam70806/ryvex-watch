# Ryvex Watch development handoff

**Current milestone** — v0.18-local. The previous candidate was v0.17-rc1 at `43a9296`. Shared inbox evidence, operator corrections and an offline community walkthrough are ready for local testing. The invitation-only beta has no live host or configured Google client. On 23 December 2026 the owner asked for a launch without any spending. The account-free [public edition](crawler/docs/PUBLIC_EDITION.md) is live on GitHub Pages. Paid services, real invitations and outreach are still not authorized.

## Resume in a fresh checkout

Start at the Git repository root. Check `git status -sb` and `git log -3 --oneline` before editing. The editable code lives in `crawler/`. The two historical ZIPs at the root are benchmark fixtures. Machine-specific notes, databases, service settings, keys, downloads and backups stay outside Git.

```sh
cd crawler
python3.12 -m venv .venv
. .venv/bin/activate
python -m pip install -r requirements-dev.txt
ruff check app edition tests *.py
ruff format --check app edition tests *.py
python verify_release.py
```

Use [staging prerequisites](crawler/docs/STAGING.md) to enable the PostgreSQL, proxy, browser and encrypted restore checks. Use a non-root Linux account with a personal temporary directory. Set `CHROMIUM` to an absolute path to a local sandboxed Chromium executable. From `crawler/` run the following.

```sh
python verify_release.py --staging --browser "$CHROMIUM"
```

The integration runner creates and stops a disposable PostgreSQL cluster. Some tests skip in a plain SQLite run. The browser provider and package responses are synthetic. Record actual counts and remaining limits in the [verification log](crawler/docs/VERIFICATION.md). An offline pass cannot validate Google consent or public reachability.

## Candidate test result

On 23 December 2026 the [populated upgrade rehearsal](crawler/docs/UPGRADE.md) passed from v0.17-rc1 to v0.18-local on SQLite and on the real beta Compose stack in a disconnected disposable guest. It covered the correction, runtime roles, container recreation, a guest reboot, an encrypted restore to a second server with a later deletion, and rollback with the old build. It was repeated for `1d0a858`, which adds the read-only `reach` operator command. No other application code has changed since `6ee1518`.

With the new scripts included, the release check verified 175 files and passed 178 SQLite tests with 36 opt-in skips, plus the seven original worker tests. The full PostgreSQL, HTTPS, Chromium and encrypted recovery run passed all 214 tests. The three separate scale checks passed, again marking 990 earlier deliveries and sending 988 new notices. The archive for this checkpoint has SHA-256 `c99c65e5dbf53ff3d8f98b6584e4481cd2b1b1174a7e17de766c4534c17f616c` on Python 3.12 Linux. The earlier v0.18-local archive from 21 December was `0aab779bcba847157f47ddb1830622b732478bd97a8626513465477949debecc`.

After the public edition was added, the release check verified 204 files and passed 195 SQLite tests with 36 opt-in skips. That archive has SHA-256 `845cc2b5177fbfe26e0238aecc8cee206e16ae0737c547290ca7e7d1d9eef5d3`. The PostgreSQL, HTTPS and browser staging suite was not repeated, because the application itself did not change.

The public site and the workspace were then given one shared look, and three faults that could stop the unattended checker were fixed. GitHub now runs every suite on each push, so read the [latest run](https://github.com/faizalam70806/ryvex-watch/actions/workflows/checks.yml) for current counts and the archive digest. The [verification log](crawler/docs/VERIFICATION.md) records what was checked by hand.

The release ZIP is built from `crawler/`. Local archives stay out of Git. The [community replay](previews/replay-v0.18.md) in the repository can be reproduced with `python -m app.community_replay` and a new output filename. The browser walkthrough uses simulated data only. The Google secret rotation drill in the notes was last run for v0.17-rc1. No milestone has used a real Google client.

## Product and boundaries

Kestrel monitors public PyPI wheel metadata for Windows Python upgrades. Users choose packages that need to work together, inspect why files match or fail, and receive confirmed changes. A file match still needs a real build test. See [product research](PLANS.md), [crawler design](Ask-a-crawler.md) and [the operating guide](crawler/README.md). Keep the Three.js patrol optional and make decisions available from ordinary pages. Label every simulation.

| Area | Start here |
| --- | --- |
| Scheduling, leases and retries | `crawler/app/jobs/worker.py`, `crawler/app/sources/pypi.py` |
| Catalog, private missions, reviewed copies and notices | `crawler/app/domain/` |
| FastAPI, templates and static browser code | `crawler/app/web/` |
| Public website, feeds and alerts | `crawler/edition/`, [guide](crawler/docs/PUBLIC_EDITION.md) |
| Original network demo | `crawler/src/` and `crawler/build.py`. Rebuild generated `Kestrel.html` after source changes. |
| Database | `crawler/app/db/`, Alembic revision 009, [role setup](crawler/docs/POSTGRES.md) |
| Operator controls | `crawler/app/pilot.py`, `crawler/hosted.py`, [beta guide](crawler/docs/HOSTED.md) |
| Recovery | [PostgreSQL restore](crawler/docs/RECOVERY.md) and [desktop operations](crawler/docs/OPERATIONS.md) |

The trusted desktop service uses loopback port 8180 and real local SQLite records. Do not point staging at it. The code-based member pilot is separate from the Google beta. The latter uses a dedicated PostgreSQL volume, restricted web and scheduler logins, a one-shot migration service and Nginx in front of loopback port 8182. Never mix the pilot and beta Compose projects or use an owner connection for HTTP.

## Shared alert workflow

- `crawler/app/web/mailbox.py` serves individual alerts and filtered pages. Historical evidence is scoped to a confirmed change on an owned mission or an active reviewed copy. Keep both the inbox and personal export redacted after withdrawal.
- `crawler/app/domain/corrections.py` uses the existing store writer lock. Operators must inspect the [preview](crawler/docs/CORRECTIONS.md) before using the apply flag. A normal withdrawal ends the follow list and cannot deliver corrections retroactively.
- Test the 008 → 009 upgrade on disposable data. The desktop database was left unchanged. Before any real upgrade, make a verified backup. For a PostgreSQL installation read [role setup](crawler/docs/POSTGRES.md). Apply both policies and use matching components.

## Next decisions

The public edition needs no decision to keep running. The items below apply to the version with accounts.

1. **Local upgrade rehearsal is complete.** Repeat it with `python upgrade_lab.py --new HEAD` for each candidate, and on Compose before changing a populated host. Follow [next tasks](docs/NEXT_TASKS.md) for what remains.
2. When the owner authorizes hosting, use the [host checklist](crawler/docs/HOSTED.md). Verify DNS, TLS renewal, tester access restrictions, a real Google sign-in and return, revocation and a recovery drill on a separate host. Never request secrets in chat.
3. After explicit participant approval, validate the first small invited cohort before adding more sources. Test a private mission, reviewed publication, follow, notification and decision. Use the [pilot measurement rules](crawler/docs/VALIDATION.md). The offline community replay is practice only. Synthetic runs do not count as adoption.

At each tested checkpoint update this file and the changelog, inspect the staged diff for private data, and verify the remote branch after an authorized push. If a change is in progress, leave the next reproducible command and blocker here.
