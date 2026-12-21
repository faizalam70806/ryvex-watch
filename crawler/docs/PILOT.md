# Local multi-user pilot

This is an optional, operator-managed environment for testing the community workflow in different browser profiles on the same computer. The main launcher still opens a single local operator workspace. There is no published service, hosted identity provider, outbound email or payment integration.

## Run with independent workspaces

Activate the virtual environment as described in [operations](OPERATIONS.md). Start `python -m app --members --port 8181` and open [the pilot](http://127.0.0.1:8181/login). This mode can use the same schema as the local operator. Private pages require a session and the operator's original private records remain in the separate local workspace. Do not run a second single-operator listener on a computer shared with untrusted users.

Use a separate terminal with the same virtual environment and database configuration. Run `python -m app.pilot code lab-lead` to create or reopen a member workspace. The handle is private and must begin with a lowercase letter. The generated code is displayed once. Keep it out of source, web URLs and screenshots. It lasts 15 minutes and is invalidated by issuing a new code for that handle. A successful sign-in creates a 12-hour HTTP-only SameSite Strict browser cookie. Use a second browser profile for a second member. The operator can expire every active code and session for a handle using `python -m app.pilot revoke lab-lead`.

The operator controls access to the command line. People with access to the same OS account, shell, database or other services on the same HTTP host are inside the trust boundary. Cookies are scoped to hosts, not ports. The loopback pilot is for trusted testing only. Use the separate Docker database below if simultaneous test data must stay out of your normal database.

## Manage an account

Open the profile icon for active sessions, sign-out controls, data export and deletion. The [beta guide](BETA.md) covers those controls and a separate invitation-only Google sign-in environment.

## Review and follow a copy

1. Make a private mission, select **Share a copy**, read every rule and submit a different non-identifying public title. Only this pilot's directory is involved. Submitted copies have no active scheduler yet.
2. The operator runs `python -m app.pilot pending`. Review names for private information or spam and check that the listed rules form a meaningful set. Use `python -m app.pilot approve ID` or `python -m app.pilot reject ID` with the submission ID. Approved copies are visible to anyone with access to this pilot, including signed-out visitors. A duplicate package and target rule set cannot be approved twice.
3. Open **Discover** from another profile, search by package and choose **Follow**. A follow subscribes to this exact copy without adding a project request. Mute stops future notices. Unfollow removes the subscription. **Make private copy** preloads an editable new mission without importing followers or history.
4. Private edits stay private. A listed copy has a separate history beginning at approval. To withdraw it, open **My shared copies** and confirm withdrawal. The operator can also use `python -m app.pilot withdraw ID`. This archives its monitor and ends subscriptions. Independent forks survive. Existing public notices hide a withdrawn title.

The pilot limits an invited user to three unarchived private missions, one proposal in 24 hours, five active submissions and five new responses per 24 hours. The operator and the shared catalog have separate 24-mission limits. A process-local rolling window limits login attempts to 12 per client address per minute. Other writes are capped at 120 per minute per workspace, with separate limits for opening event streams (30) and generating comparisons or reports (24). Account exports are limited to three per minute. SQLite limits reset on restart. On PostgreSQL, member windows persist across processes. Additional global ceilings allow 36 sign-in starts and 72 callbacks per minute. PostgreSQL stores short-lived action timestamps and a workspace reference or one guest bucket. It never stores the client address in a request window. All copies use the same approved PyPI project pool. No arbitrary source URLs are accepted.

## Private decisions

The inbox lets a recipient record or clear a decision on each confirmed notice. These are separate from the directory’s feedback and ranking. See [the validation guide](VALIDATION.md).

## Feedback and reputation

Only after confirming the participant is an independent person, the operator can run `python -m app.pilot verify HANDLE`. Exclude staff and test accounts. Verification is manual. The command `python -m app.pilot unverify HANDLE` removes eligibility and the optional alias. Verification and sign-in access are distinct controls.

A verified follower can mark a **confirmed** discovery useful, report a failed build or flag the evidence. Choices may be updated or cleared while unreviewed. Reports leave the original registry facts untouched. `python -m app.pilot responses` lists response identifiers and package evidence without exposing voter handles. After reviewing PyPI files, the operator can use `dismiss RESPONSE_ID` for a false evidence report or `invalidate RESPONSE_ID` to remove an ineligible vote. For a substantiated error, [preview a correction](CORRECTIONS.md) **before withdrawing the listing**. Applying the correction handles withdrawal and a scoped inbox notification together. Investigate the evaluator before allowing republication.

Verified curators can choose a distinct public alias under **My shared copies** and remove it later. The monthly UTC directory ranking is hidden until at least three curators each have five distinct eligible supporters and two confirmed discoveries marked useful. Each supporter counts once per curator. Self-votes, unverified activity, withdrawn listings and invalidated responses are excluded. No test accounts, synthetic votes or example listings are preloaded.

## Optional local Compose topology

The Compose file separates migration, FastAPI, the scheduler and PostgreSQL 16. It maps only the member web service to 127.0.0.1:8182. Use a new volume. Supply distinct high-entropy values for `RYVEX_ADMIN_PASSWORD`, `RYVEX_DB_PASSWORD`, `RYVEX_WORKER_PASSWORD` and `RYVEX_WEB_PASSWORD` through the local environment. Never put them in source. On first initialization, the bootstrap scripts create separate roles for migrations, web access and the scheduler. See [PostgreSQL setup and upgrades](POSTGRES.md) for existing volumes. Changing the environment later does not rotate stored credentials.

Run `docker compose config --quiet`, then `docker compose up --build -d`. Check `docker compose ps`, `docker compose exec worker python -m app.ops status` and `docker compose run --rm --no-deps migrate python -m app.pilot code lab-lead`. Open [the container pilot](http://127.0.0.1:8182/login). Stop with `docker compose down` to retain the volume. This topology is provided for local validation. The [VM rehearsal](VERIFICATION.md) covered the private beta override. Validate the standalone pilot separately.

## Before external hosting

Validate the separate OIDC launch path with real credentials, test end-to-end deletion and restore, and review the correction log and its deletion rules, add retention jobs and an encrypted off-host restore drill. The PostgreSQL pilot enforces row policies in addition to application checks. SQLite relies on the application for separation. Do not expose this pilot on a public address. The product validation gate in the project plan remains open.
