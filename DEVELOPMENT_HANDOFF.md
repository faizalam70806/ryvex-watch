# Ryvex Watch development handoff

**Current milestone** — v0.18-local. The previous candidate was v0.17-rc1 at `43a9296`. Shared inbox evidence, operator corrections and an offline community walkthrough are ready for local testing. The invitation-only beta has no live host or configured Google client. No deployment, paid services, real invitations or outreach have been authorized.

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

On 21 December 2026 the v0.18 rehearsal verified 170 release files and 72 relative documentation links. All seven original worker tests passed. SQLite passed 170 tests with 36 opt-in skips. The complete PostgreSQL run passed all 206 tests, including isolated HTTPS, simulated Google responses, Chromium and encrypted recovery. The three separate scale checks also passed. In the 1,000-follower scenario, 990 earlier deliveries were marked and 988 new notices reached still-eligible workspaces. See the [verification notes](crawler/docs/VERIFICATION.md).

The final v0.18-local archive SHA-256 is `0aab779bcba847157f47ddb1830622b732478bd97a8626513465477949debecc` on Python 3.12 Linux. A separate disposable SQLite rehearsal used the v0.17-rc1 ZIP to create a mixed private and shared delivery, save a decision and flag the evidence. After backing up, the new ZIP migrated the copy to 009. A correction and second backup/restore retained the private evidence, read time, decision and ledger. The withdrawn title stayed hidden and prior credentials were absent.

The release ZIP is built from `crawler/`. Local archives stay out of Git. The [community replay](previews/replay-v0.18.md) in the repository can be reproduced with `python -m app.community_replay` and a new output filename. The browser walkthrough uses simulated data only. The disconnected VM reboot and Docker rotation drill in the notes were last run for v0.17-rc1. This milestone did not rerun them or access a real Google client.

## Product and boundaries

Kestrel monitors public PyPI wheel metadata for Windows Python upgrades. Users choose packages that need to work together, inspect why files match or fail, and receive confirmed changes. A file match still needs a real build test. See [product research](PLANS.md), [crawler design](Ask-a-crawler.md) and [the operating guide](crawler/README.md). Keep the Three.js patrol optional and make decisions available from ordinary pages. Label every simulation.

| Area | Start here |
| --- | --- |
| Scheduling, leases and retries | `crawler/app/jobs/worker.py`, `crawler/app/sources/pypi.py` |
| Catalog, private missions, reviewed copies and notices | `crawler/app/domain/` |
| FastAPI, templates and static browser code | `crawler/app/web/` |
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

1. **Next local task** — rehearse a v0.17-rc1 → v0.18-local upgrade and backup restore on a populated, disconnected Compose volume. Include a mixed private and shared alert, then issue a correction, restore and check the inbox and restricted roles. Preserve the binding key and database credentials. Keep all test accounts synthetic.
2. When the owner authorizes hosting, use the [host checklist](crawler/docs/HOSTED.md). Verify DNS, TLS renewal, tester access restrictions, a real Google sign-in and return, revocation and a recovery drill on a separate host. Never request secrets in chat.
3. After explicit participant approval, validate the first small invited cohort before adding more sources. Test a private mission, reviewed publication, follow, notification and decision. Use the [pilot measurement rules](crawler/docs/VALIDATION.md). The offline community replay is practice only. Synthetic runs do not count as adoption.

At each tested checkpoint update this file and the changelog, inspect the staged diff for private data, and verify the remote branch after an authorized push. If a change is in progress, leave the next reproducible command and blocker here.
