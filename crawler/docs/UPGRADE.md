# Rehearse a populated upgrade

Two scripts replay the same synthetic story across two real releases. One runs anywhere with Git and the project environment. The other runs the beta Compose stack on a disposable, disconnected Docker host. Neither opens the desktop workspace, contacts PyPI or Google, or uses a real account.

The story has a publisher, a verified follower who also owns an overlapping private watch, a follower who mutes after delivery, and an unrelated member. Scripted replies produce a baseline, a new match and its confirmation. The follower reads the grouped alert, records a decision and flags the shared evidence. All of that happens on the **old** release.

## Quick check on SQLite

```sh
python upgrade_lab.py
python upgrade_lab.py --new HEAD
```

The defaults compare v0.17-rc1 (`43a9296`, schema 008) with v0.18-local (`6ee1518`, schema 009). Use `--new HEAD` for a later candidate with the same schema head. Both trees come from `git archive`, so uncommitted changes are not included. It needs full Git history and takes about 20 seconds. The release ZIP has no history, so run this from a clone.

It hashes every row before and after each step. It checks a repeated migration, a preview without writes, two simultaneous operators, a separate restore, deletion on the restored copy, and a rollback using the old build with its own backup.

## Compose on a disposable host

Use a virtual machine or spare host that holds nothing else. The script stops unless the Docker engine has **no containers and no volumes** and the host has no outbound access. It uses the real `ryvex-beta` project name, so never point it at a beta host.

1. While connected, install Docker with Buildx and Compose v2, PostgreSQL 16 client tools, age and Python 3.12. Export both releases with `git archive`. Fill `deploy/wheels` in both trees and pull the two base images as described in [Staging](STAGING.md). Install `requirements-dev.txt` in a virtual environment.
2. Copy `upgrade_probe.py`, `upgrade_lab.py`, `upgrade_compose.py`, `staging.py`, `verify_release.py`, `bundle.py` and `build.py` from the candidate into a separate tools directory.
3. Disconnect the host. For QEMU user networking, `restrict=on` blocks outbound traffic and keeps a forwarded SSH port.
4. Run the rehearsal with a new private working directory. Reboot the host afterward and run the second command without starting Compose yourself.

```sh
python upgrade_compose.py OLD/crawler NEW/crawler WORK
python upgrade_compose.py OLD/crawler NEW/crawler WORK --after-reboot
```

Allow about three minutes. Most of it is waiting for container health checks.

| Step | What must hold |
| --- | --- |
| Old stack | Schema 008, `check_host.py` passes, each member sees only their own inbox through the restricted web role |
| Upgrade | Same volume, settings and sessions. Schema 009 twice. Existing rows unchanged. New image in use |
| Correction | Preview writes nothing. Two operators race and one wins. One eligible follower is told once |
| Roles | Web and worker logins are refused the correction ledger, credentials and identities |
| Restart | Containers recreated on the same volume without another delivery |
| Restore | Encrypted archive into a second server. Runtime logins blocked until review. An account deleted after the backup stays deleted. Old sessions refused |
| Rollback | Old image refuses 009. It serves its own backup at 008 |
| Reboot | Docker restores the same images, volume and rows |

The working directory holds synthetic passwords, the age key and archives. Delete it with the disposable host. A failed run leaves its containers in place for inspection. Start the next run on a clean engine.

## For a real upgrade

This is evidence for the procedure in [PostgreSQL setup](POSTGRES.md), not a tool for performing it. Take and test a backup of the actual database first. Never downgrade a database after a correction has been applied. Return to the older build only with its matching backup, then [reconcile](RECOVERY.md) deletions and access changes made since.

The rehearsal does not cover off-host transfer, public TLS, real Google consent, production data volume or a different processor architecture. See the [verification log](VERIFICATION.md) for recorded results.
