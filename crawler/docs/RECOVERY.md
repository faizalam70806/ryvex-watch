# Encrypted PostgreSQL recovery · v0.12

Use an operator machine with the project environment, PostgreSQL 16 client tools, psycopg and the [age CLI](https://github.com/FiloSottile/age). Operators run these commands outside the web and scheduler containers. They apply only to a dedicated Ryvex PostgreSQL installation. The single-user SQLite backup commands remain in [Operations](OPERATIONS.md).

## Practice first

Run `python verify_postgres.py --staging` as described in the [staging guide](STAGING.md). Its encrypted restore exercise uses two isolated databases, a disposable local age identity and synthetic records. It checks a truncated archive, an existing archive name, an exposed recovery target, a second restore into a populated target and both runtime roles after recovery. The test does not upload a backup or retain the temporary key.

## Back up

1. Provision an age identity separately on a trusted recovery machine. Protect its secret file and independently back up the beta identity binding key. Use only the public native age recipient on the backup machine. Verify the recipient using a trusted channel before automating exports.
2. Select the intended PostgreSQL server explicitly using `PGHOST`, and `PGPORT` if needed. Use a private password file or secret manager for the owner role `ryvex_app`. Use verified TLS for a remote connection. The recovery CLI uses libpq connection settings and ignores RYVEX_DATABASE_URL. The local Compose database is deliberately unpublished. Run from an operator environment with approved database access and keep its port private.
3. Set `RYVEX_BACKUP_RECIPIENT` to the public age recipient. Choose a new path on a protected filesystem with hard-link support. The following example assumes a private backup directory already exists.

```sh
umask 077
python -m app.recovery backup --database ryvex \
    --recipient "$RYVEX_BACKUP_RECIPIENT" \
    "$HOME/ryvex-backups/ryvex-$(date -u +%Y%m%dT%H%M%SZ).dump.age"
```

The [custom-format pg_dump](https://www.postgresql.org/docs/16/app-pgdump.html) stream goes straight to age. The CLI publishes the output only after both processes succeed. It excludes credential, in-progress login and request-window rows. The archive includes private mission and decision history. Treat the ciphertext as confidential too. Keep it under a retention policy and document which deletions and access changes occurred after each backup.

## Restore offline

Restore only a trusted archive from a known operator. Encryption to a public recipient does not establish who wrote the archive. PostgreSQL restores can execute SQL supplied by the archive. Confirm provenance before opening it.

1. Use an isolated target server with the three application roles already present and no serving processes. As its administrator, create a fresh database named `ryvex_restore_NAME` with a lowercase suffix. Revoke default public access. The example uses psql's database selection command.

```sql
CREATE DATABASE ryvex_restore_drill;
REVOKE ALL ON DATABASE ryvex_restore_drill FROM PUBLIC;
GRANT CONNECT ON DATABASE ryvex_restore_drill TO ryvex_app;
\connect ryvex_restore_drill
GRANT USAGE, CREATE ON SCHEMA public TO ryvex_app;
GRANT USAGE ON SCHEMA public TO ryvex_worker, ryvex_web;
```

2. Close the administrator session on the target. Set PGHOST to the recovery server. Use a private operator-owned age identity file with mode 0600 and no group or other access. Set TMPDIR to a private encrypted scratch filesystem with space for a decrypted custom archive. Supply the trusted archive and key paths via shell variables.

```sh
python -m app.recovery restore --database ryvex_restore_drill \
    --identity "$RYVEX_RECOVERY_IDENTITY" "$RYVEX_ENCRYPTED_ARCHIVE"
```

The CLI authenticates the full archive into an anonymous temporary file before invoking [pg_restore](https://www.postgresql.org/docs/16/app-pgrestore.html) in a single transaction. It checks the public schema and requires that the web and worker roles lack CONNECT. It then clears stale leases, sessions, login flows and request counters, disables all linked identities, suspends scheduling and resets the heartbeat. A failed restore or hold step must leave the destination isolated. Investigate using a fresh target.

3. In a separate operator shell, point RYVEX_DATABASE_URL at the recovered database as ryvex_app. Run `python -m app.db.migrate --web-policies` and `python -m app.ops status`. Confirm suspension, evidence and queue state. No runtime connections should be enabled yet.
4. Reconcile deleted accounts, unlisted copies, disabled identities and moderation changes against an independent record. Restoring a snapshot alone cannot recover decisions made later. Ensure expired public copies and deleted data cannot reappear. Do not attach the web server until this review passes. Re-enable only reviewed identities. Keep the previous scheduler stopped before resuming a replacement.
5. Validate the runtime grants and web preflight on the isolated host. Use a controlled test account before allowing participants back. Record restore duration and compare it to the team's recovery goals.

Use the review workflow below for deletion reconciliation. An operator still needs to select an off-host backup destination, transfer the encrypted records and manage key rotation.

## Reconcile privacy decisions · v0.9

The review is designed for a small invite-only cohort. Keep an independent record of account removals, disabled logins, withdrawn public copies, muted or ended subscriptions, paused watches and moderation decisions. The following optional command captures a consistent read-only snapshot of opaque IDs and state on the active source. Use new paths each time. Protect the encrypted record separately from the full backup and the private age key. Test its recovery and include records in retention and deletion policies.

```sh
python -m app.reconcile record --database ryvex --recipient "$RYVEX_RECIPIENT" "$RYVEX_RECORD"
```

Each inventory represents one point in time. Record the database and UTC capture time. An independent operator log must cover the gap after the most recent record. Capture records following relevant decisions and before a planned recovery. Absence from one record is insufficient evidence for erasure. Never infer the identity of a workspace from a reused handle. The inventory omits private names, provider references, watch contents and vote choices. A separate disabled list is present only in source records. Public alias changes require separate review.

After restoring, installing the policies and checking the hold, close all database sessions on the target. Use a private, encrypted working directory outside the repository with umask 077. Set PGHOST for the recovery server and authenticate as ryvex_app. Use the age identity only on a trusted operator machine. Inspect the decrypted record only after successful decryption.

```sh
umask 077
age --decrypt --identity "$RYVEX_RECOVERY_IDENTITY" "$RYVEX_RECORD" > current.review.json
python -m app.reconcile prepare --database ryvex_restore_drill restored.review.json
```

Compare immutable IDs in both files with the independent log. In restored.review.json edit only the decisions object. Each row begins as review except for existing deletion requests, which must remain erase. Retain leaves that item as captured in the older backup. It cannot recreate later changes. If a newer record has no trustworthy match, keep the recovery offline until the discrepancy is resolved.

| Section | Inventory values following the key | Permitted decisions |
| --- | --- | --- |
| members | Pending erasure, verified, has public alias, creation time | retain, hold, erase |
| copies | Curator workspace, state | retain, withdraw |
| responses | Owner workspace, last update time | retain, invalidate |
| watches | Owner workspace, active revision | retain, pause |
| follows | Muted flag, with workspace/publication as key | retain, mute, remove |

For held and erased accounts, mark their watches pause, copies withdraw, responses invalidate and follows remove. Remove all subscriptions to withdrawn copies. Hold also clears verification and the public alias. Pending erasures cannot be cancelled. Erase removes private history and published monitors using the existing account cleanup procedure. It keeps independent forks and shared source observations. Review responses to removed copies in the operator log as these are removed with the copy on erasure.

```sh
python -m app.reconcile preview --database ryvex_restore_drill restored.review.json
# After reviewing all counts, set REVIEW_DIGEST to the printed confirmation.
python -m app.reconcile apply --database ryvex_restore_drill restored.review.json --confirm "$REVIEW_DIGEST"
```

Only a paused recovery database with all identities disabled, no sessions, no parallel connections and both runtime roles denied CONNECT qualifies. The tool checks the inventory against the target and requires a matching digest of the reviewed decisions. The digest detects accidental edits. It cannot authenticate the reviewer or establish that decisions are correct. Apply commits the reconciled changes together, clears old one-off requests and recalculates shared deadlines. It never grants access, re-enables an identity or resumes scheduling. Resolve any remaining differences, review aliases and verify the final queue before considering those steps. Treat review files as private records and follow your retention policy.

## Export from the private Compose stack · v0.12

Use the host's Python 3.12, Docker CLI and age executable. Check the selected Docker context before proceeding. Use a trusted operator account, a confirmed public recipient and a private backup directory outside the project. The database port stays unpublished. Run the following from the crawler directory.

```sh
umask 077
docker context show
python3 backup_container.py --recipient "$RYVEX_BACKUP_RECIPIENT" \
    "$HOME/ryvex-backups/ryvex-$(date -u +%Y%m%dT%H%M%SZ).dump.age"
```

The tool looks for the ryvex-beta project, checks the database health, volume and port mappings, and pins the inspected container ID for both the registry query and export. Finish any one-off Compose tasks first. It runs pg_dump as the database owner ryvex_app through the official image's local Unix socket. If local socket authentication has been customized, use the native operator workflow with approved authentication. Avoid opening a database port to make the command work.

The dump streams into age on the operator machine. The same exclusions as the native export apply. A new archive name is published only after both programs exit successfully. This is a database snapshot. Continue keeping the independent privacy records described above. Protect and transfer the archive to the approved backup location, then use the isolated restore and reconciliation procedure. Never attach runtime roles directly to an unreviewed restore.
