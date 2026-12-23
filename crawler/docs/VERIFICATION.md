# Ryvex Watch · Pilot checks

Tested locally on 20–23 December 2026 IST. Python 3.12 on Linux. The distributed source has no populated workspaces or credentials. The original installation has one local Data lab mission with four projects on a six-hour schedule.


## New look and unattended repairs · 23 December 2026

The full suites now run on GitHub for every push. See the [workflow](https://github.com/faizalam70806/ryvex-watch/blob/main/.github/workflows/checks.yml).

- [Run 51345913664](https://github.com/faizalam70806/ryvex-watch/actions/runs/51345913664) passed 197 SQLite tests with 36 opt-in skips, 233 tests on PostgreSQL 16 with the private HTTPS proxy and Chrome, and the three scale checks. The spider was redrawn afterwards. The workflow page shows the result for the current commit.
- About 34,500 malformed requests against a disposable SQLite workspace, with the rate limiter bypassed, caused no server error. Another 14,878 ran with the limiter on.
- Two faults were reproduced before they were fixed: a refused package that never resumed, and a site build that stopped when a new package failed its first check. Each has a test.
- The live site was opened at 1366 and 390 pixels wide. Package choice by mouse and by keyboard, shared links, fonts and the patrol worked with no console errors.
- The first real change arrived: psycopg-binary 3.3.11 settled as ready for both x64 targets. It was ready before and after, so no alert was due and none was sent.

Not yet observed: a run started by the schedule itself, an alert from a real change, email arriving in a mailbox, or any real visitor.

## Public edition · 23 December 2026

The [public edition](PUBLIC_EDITION.md) ran end to end on GitHub.

- The first check, made from the development computer, recorded all 24 packages with no errors. GitHub then repeated all 24 itself, also with no errors.
- The home page, patrol, package page, feeds, sitemap and missing-page response were loaded from the public address. The browser console was empty. The watch builder, version rules, saved watch, visit comparison and a hostile watch name were exercised in a local copy at phone and desktop widths.
- The real alert code posted one made-up change to a temporary locked issue and posted nothing on an immediate second run. That issue and its branch were deleted.
- The 17 synthetic tests cover confirmation delays, failures, rate limits, feeds, links, export contents, and 290 version rules compared between the browser code and `packaging`.
- A sample ARM64 project was built on the live site by clicking, then saved, reopened, switched to x64, shared as a link and removed. A `pip install --dry-run` for all 96 package and target pairs agreed on 94. The other two were a psycopg-binary release from the same hour that was still being confirmed.

Not yet observed: a run started by the schedule itself, an alert from a real PyPI change, email arriving in a subscriber's mailbox, or any real visitor.

## Evidence reach command · 23 December 2026

- Commit `1d0a858` adds the read-only [`reach` command](CORRECTIONS.md) for operators. It has no migration and no web route. One test covers private counts, a silent baseline, another rule, another target, corrected alerts and a refused identifier, on SQLite and PostgreSQL.
- The full staging run passed 214 tests with PostgreSQL 16.16, Nginx 1.24.0, age 1.1.1 and Brave 159. SQLite passed 178 with 36 opt-in skips, and the three scale checks passed.
- Repeated the [Compose upgrade rehearsal](UPGRADE.md) from `43a9296` to `1d0a858` in the same offline guest, including the reboot. The new local image ID was `sha256:d40a7ff02b27fc1f6cc239e36d89b8e55f0b7c7d2d78f637a29aaa04d1b00329`. The limits listed below still apply.

## v0.18-local populated upgrade · 23 December 2026

- Replayed one synthetic story from v0.17-rc1 (`43a9296`, schema 008) to v0.18-local (`6ee1518`, schema 009) with [the upgrade scripts](UPGRADE.md). No application code changed for this exercise.
- The Compose run used a disposable Linux amd64 guest with four virtual CPUs, 1,900 MiB RAM, Docker Engine 29.1.3, Compose 2.40.3, PostgreSQL client 16.16 and age 1.1.1. QEMU blocked outbound traffic before any project container started, and only a loopback SSH forward remained. Both images were built from the 30 locked wheels with build networking disabled. Local image IDs were `sha256:e8b73687ec296988b6d7963afb884649db9a90254434eaebf978dfe6b93fe904` for the old release and `sha256:11a24ebe1ddda1fb3ff2612947d7f913c1703e8da50f3dc934883c00a9f29a7a` for the new one. Base images were Python `sha256:d348349087e79cfc52b4a3eda389c62ff9cee8f71f01cafb9e0f4e3e7eb70c14` and PostgreSQL `sha256:8c56a5f8982cf54400049fdfa1887ac6c3894f9a3c2e1c96646a69a7b9751084`, newer than the v0.12 list.
- The same database volume reached 009 twice. All 16 compared tables kept identical rows, including the grouped alert, its decision and read time. Beta sessions opened before the upgrade still worked. The preview wrote nothing. Of two simultaneous operators one succeeded, and one eligible follower received one correction. The web and worker logins were refused the ledger, credentials and identities. Recreating the containers and rebooting the guest added no delivery.
- An encrypted backup of the corrected state was restored to a second PostgreSQL server with separate credentials. Runtime logins could not connect until the review finished. An account deleted after the backup was erased during reconciliation, old sessions were refused, and the redacted inbox and ledger matched the source. The old image refused schema 009 and served its own earlier backup at 008.
- The SQLite version of the exercise also passed, including deletion of the publisher on the restored copy. Seven new tests cover the scripts and include negative controls for duplicate, unredacted and misdirected deliveries.
- The first Compose attempt stopped at the rollback step because the script ran the new image where it meant to run the old one. The script was corrected and the full run repeated. No product defect was found.
- Not covered: Nginx and TLS in front of the upgraded containers, off-host transfer, live polling, real Google consent, production data volume, or another processor architecture. Sessions were issued directly in the lab database, not through a provider sign-in.

## v0.18-local · 21 December 2026

- Local rehearsal only. No participant, live identity provider, production ingress or commercial result is represented here. A new restricted browser workflow exercised a follower report, trusted correction, historical redaction and the return link at 320 pixels.
- In one disposable PostgreSQL run, 1,000 synthetic followers included ten initially muted. The 990 deliveries were annotated. One later mute and one departure left 988 eligible follow-up recipients. A single notice lookup and a single batched insert were observed for corrections, in addition to updates and other queries. The local correction transaction took 186.9 ms in that run. It holds the writer lock, so measure again with realistic history before increasing cohort size.
- The saved community walkthrough exercised all five states at 320, 375 and 1280 pixels in an offline Chromium profile with JavaScript disabled. Its file request was the only network event observed. The synthetic roles and package decisions never enter the selected application database.
- Use the [staging commands](STAGING.md) to rerun the full verification. The repository handoff records the final portable archive digest and suite counts. The v0.17 disconnected VM results below apply to that older build.

## v0.17-rc1 · 21 December 2026

- The [Google secret change](HOSTED.md) used two synthetic credentials for one client. In an isolated PostgreSQL test, a member created a private mission, signed out and signed in through a freshly configured application with no new invitation. The same private mission opened and one linked identity remained.
- The opt-in callback rehearsal contacted only the local TLS listener. It rejected an untrusted certificate and an unexpected client ID. Successful cancellation left no flow or session, did not consume a pending invitation, and made zero token exchanges or signing-key requests.
- The disconnected Linux amd64 guest used 2 virtual CPUs, 1,664 MiB RAM, PostgreSQL 16, Docker Engine 29.1.3, Compose 2.40.3 and Nginx 1.24.0. The Python and PostgreSQL base configuration IDs matched the v0.12 list below. The application image built from locked wheels with network access disabled. Its local ID was `sha256:ad2dbf3f2f0e2262487e7b30c7098cc449b6af7389698d2edc08ba8e398fcee9`.
- The guest ran the Docker acceptance and loopback callback checks before and after the change. Only the web container was recreated. The database and worker retained their container IDs and the pending invitation kept its original handle and expiry. The web container reported the expected synthetic secret without printing its value. On reboot the guest started Docker and Nginx without rerunning Compose up. The candidate secret, invitation and expiry survived and the same host and cancellation checks passed.
- A real Google web client, external TLS, address restrictions on the intended network, off-host recovery and participant testing remain open. The disconnected VM could exercise local cancellation only. Signed provider responses were simulated in the separate browser and PostgreSQL tests.

## v0.16 · 21 December 2026

- Prepared a private configuration from a synthetic Google web client using [the host setup utility](HOSTED.md). Checked role credentials, exact redirect, output permissions, existing files, environment precedence, listener restrictions and startup policy. Nginx denied a second loopback address before the application received the request.
- Ran first sign-in, cancellation, retry, sign-out, returning sign-in and denied access in a Chromium tab against the local provider. Simultaneous first sign-ins claimed a single invitation once. One provider subject could claim only one of two invitations. Replacing an invite during consent invalidated the older flow. The enrollment command queried synthetic identities only.
- Built the final application image offline in a disposable Linux amd64 VM with two virtual CPUs, 1,664 MiB of RAM and no external network adapter. Docker Engine 29.1.3 used Compose 2.40.3, the locked wheels and the same two image IDs recorded under v0.12. The local application image ID was `sha256:7f80f8d50c59279bca2f7c6391194380d874dfd3d28f0e37271b16ea307367a5`.
- The first boot and a second boot of the same virtual disk passed Docker and loopback HTTPS checks. On the second boot the guest launched Docker and the proxy without calling Compose up. The web, worker and database reached healthy, the migrator stayed exited with status 0, and the one pending invitation remained. Only 127.0.0.1 port 8182 was published by Docker.
- The VM used a temporary certificate and synthetic credentials. The browser suite used separate native test processes. Public DNS and TLS, real Google consent, off-host restore and participant acceptance still need verification. This test does not establish production capacity.

## v0.15 · 21 December 2026

- A disposable desktop configuration passed enable, repeat enable, status, disable and conflict tests. The Linux desktop entry validator accepted the file. GLib invoked a harmless fixture from paths containing spaces, Unicode and shell metacharacters. No real login setting was changed. An actual logout and login remains untested.
- Headless Brave opened an isolated local status page with simulated successes and a 429. The test checked desktop and phone widths, the recorded response, chart selection, a simulated 503 during refresh, pause and recovery. Independent database tests cover bucket boundaries, failed responses, active claims, source delays and suspensions. The member view excludes operator activity.
- No database migration is required from v0.14. The prior Docker rehearsal covers the earlier v0.12 image.

## v0.14 · 21 December 2026

- The worker now assigns change IDs together, checks all affected revisions in groups of up to 300 and groups notices by observation, change kind, target and owner. Each workspace receives only its own private items and qualifying public subscriptions. No schema changes.
- In a local PostgreSQL 16.2 experiment with 1,000 synthetic one-package private watches, SQLAlchemy calls for the confirming finish fell from 9,012 to 44. The median across three runs fell from 2,975.97 to 1,054.67 ms. With 10,000 synthetic followers the equivalent medians were 1,124.71 and 1,132.28 ms. Each run delivered to 9,900 followers and the original private owner. Exactly 100 follows were muted. There was no material improvement for that shared watch.
- The benchmark compared v0.13 with an isolated candidate using the new batching logic. Other local tests overlapped some runs. It excludes source latency, browser rendering, initial setup and claim acquisition. Three trials on one laptop do not establish hosting capacity. The separate scale suite covers private and public alerts, overlapping subscriptions, muted followers and repeated completion on confirmation and regression.

## v0.13 · 21 December 2026

- The simulated HTTP 429 browser exercise kept a NumPy match while pandas was waiting. The first patrol recorded one failed check and zero gaps. After the controlled cooldown the browser requested only pandas, kept its earlier terminal rows and showed one match and one gap. Initial observations and failures created no inbox notice.
- With EventSource unavailable, a 375-pixel Chromium session received the recovery fetch once through the authenticated activity endpoint. HTTP tests exercised more than one page of events, revision changes, pause, archive, unauthorized workspaces and stopped projects. The ordinary three-profile streaming scenario also passed.
- The [staging instructions](STAGING.md) explain the synthetic inputs. The Docker image IDs below record the earlier v0.12 rehearsal. Rebuild and rerun host acceptance when deploying this release.

## v0.12 · 21 December 2026

- Ran the beta Compose stack inside a disposable Linux amd64 VM with two vCPUs, 1,728 MiB RAM and no external network adapter. Docker Engine 29.1.3 built the application from local inputs using BuildKit with networking disabled. All 30 wheels matched the [offline lock](../deploy/linux-amd64-py312.lock). A separate pip dry run rejected a modified copy of a wheel.
- On first boot and after a full Compose down and up with the volume retained, migrations exited with code zero. The database, worker and web services were healthy. The only published container port was 127.0.0.1:8182. The same synthetic workspace survived. Both [host and loopback HTTPS checks](STAGING.md) passed twice through a private Nginx proxy with a temporary certificate.
- Exported an encrypted archive directly from the running database container. Decrypted it into pg_restore on a new, access-restricted database inside the guest. Verified the synthetic workspace was present and the invitation credential absent. The [recovery hold and privacy reconciliation](RECOVERY.md) are tested separately in disposable PostgreSQL staging.
- The VM used synthetic credentials. It did not test public ingress, real Google consent, live polling, external backup transfer or production capacity. The guest was shut down after the exercise. The ordinary staging test runner still works independently of a Docker daemon.

### Tested image configuration IDs

These identify the local Linux amd64 inputs and output of this run. They are not registry manifest digests. Tags can move and a fresh build can produce a different output ID.

| Image | Version | Local image ID |
| --- | --- | --- |
| python:3.12-slim | 3.12.16 | `sha256:723f5e668f1236dad0dddf33cafd94cf6761ae91d42885cc04213133fb41d6d9` |
| postgres:16 | 16.16-1.pgdg13+1 | `sha256:ed7ec702e8139f8857382358c4cdd18602c4f57bfc30e03d7f53ddc1ca3fe4e5` |
| ryvex-watch:beta | v0.12 rehearsal | `sha256:5ef08fa07d53e4cd67930da76796c43781be0218b957bd833744a3a5a7f49ad3` |

## v0.11 · 20 December 2026

The live mission terminal passed the browser rehearsal with separate patrol and worker events. The extracted release passed seven worker tests, 96 SQLite tests with 21 optional skips and 117 full staging tests. The browser flow used simulated provider identities.

## v0.10 · 20 December 2026

- Verified a clean source archive with 117 staging tests, seven worker checks and 96 SQLite tests with 21 optional skips. The browser round trip started a patrol at a blocker, used the private cache and saved a separate exact-release watch. The original watch remained independent.
- Verified the Data lab answers and draft at widths of 320, 375 and 1300 pixels on a copy of the operator database. The live service returned healthy after an idle restart on the existing schema. No new watches were added to that installation.

## v0.9 · 20 December 2026

- From a clean archive, 115 staging tests passed with the three-profile Chromium exercise, including an actual form submission and a simulated signed identity return. The SQLite run passed 94 with 21 optional skips. Seven original worker checks passed separately. The portable demo rebuilt identically.
- Chromium exposed a null Origin on legitimate form submissions with no-referrer on the form document. Ordinary forms now use same-origin. Redirect endpoints retain no-referrer. Requests with null Origin remain rejected. Caching static assets reduced repeated traffic within a single browser profile.
- Booted worker and web as separate processes, validated authentication, private routes and clean worker shutdown. Docker checks used fixture responses and the Compose CLI. No Engine boot occurred.
- Recovered an older encrypted archive, reviewed a later encrypted inventory, removed a deleted member and the associated public copy, preserved the other member's watch and decision and kept the restored instance paused. The external backup destination remains untested.

## v0.8 · 20 December 2026

- The staging run passed 93 tests. It used PostgreSQL 16, Docker Compose 2.40.3 for configuration resolution, Nginx 1.24.0, OpenSSL and age 1.1.1 on Linux. The merged configuration kept runtime credentials separate, bound only the web port on loopback and rejected each missing setting. Docker Engine was unavailable. No image was built or started.
- The three PostgreSQL application roles authenticated with temporary SCRAM passwords on a private Unix socket. An incorrect password was rejected. The normal per-test databases use local socket trust.
- A short-lived Nginx TLS service forwarded real HTTP requests to Uvicorn. Two independent clients exercised the beta sign-in routes with a simulated identity provider. The test covered header filtering, host and origin rejection, body size, an edge rate limit, a live committed event, session revocation, deletion and cleanup. Separate tests covered cancelled sign-ins and two tabs. No Google or PyPI calls were involved.
- The encrypted local restore retained synthetic mission data and an inbox decision, rejected truncated ciphertext, refused an exposed or populated destination and held the restored scheduler and identities inactive. The original database stayed active. The recovery key was temporary. Off-host storage and deletion reconciliation after the backup still require a real recovery environment.
- For reproducible commands see [Staging](STAGING.md) and [Recovery](RECOVERY.md).

## v0.7.1 · 20 December 2026

Added a repeatable PostgreSQL restore test. It verified that a private mission, provider binding and decision survive a custom-format dump and restore. Temporary sign-in state, sessions and rate windows were absent. Both role checks passed after grant installation. A signed-out connection could not see the restored mission. A newly issued synthetic session could. This uses local disposable instances. Hosted authentication, proxy configuration and encrypted off-host recovery still need independent testing.

## v0.7 · 20 December 2026

- 87 tests passed with PostgreSQL enabled. The account workflow covered permission checks and private decision export. Tests verified deduplication, clearing an answer, the seven-day wait, the 28-day window and access to older alerts.
- The local migration rehearsal from 007 to 008 reported zero eligible beta recipients. All positive outcome counts used in tests are synthetic. There is no evidence of beta demand yet.
- Beta operation, hosting boundaries and remaining checks are in [the staging guide](BETA.md). Follow [the validation guide](VALIDATION.md) for the pilot assessment.

## v0.6 · 20 December 2026

- 85 tests passed with PostgreSQL enabled. Dedicated worker tests exercised retries, delivery, deletion, denial of sign-in and moderation data, and refusal to start with elevated privileges. A shared rate window allowed three of twelve concurrent export attempts for one account and permitted a second member's export independently.
- In a synthetic PostgreSQL workload one reviewed copy had 1,000 followers, including ten muted subscriptions. The private creator plus 990 eligible subscribers received one notice each. Three source observations covered the baseline, change and confirmation. Eight competing claims yielded one final job. Repeating the completion created no duplicate. Confirmation plus the duplicate attempt took 239.8 ms on one local run with five notice reads and five notice inserts at the SQL statement level. These numbers are specific to that run and provide no hosted capacity guarantee.
- Local upgrade from 006 to 007 passed integrity and foreign key checks. HTTP checks covered the live operator queue and privacy page. Tests covered withheld member queue details and database failure responses. The Compose mapping was parsed with distinct migration, web and worker credentials. The real container stack and live Google return remain untested.
- Use this release or later for Google staging. The v0.5 form policy did not allow a browser redirect to the provider consistently. The login page and authorization response now both allow the Google origin for the sign-in form, with tests for that directive.

## v0.5 · 20 December 2026

- The PostgreSQL-enabled suite passed 78 tests, including signed test tokens, authorization state and browser binding, rejected or disabled accounts, cross-mode session separation, account data exports and multi-member deletion. Provider traffic was simulated locally. No Google client was configured.
- Checked the account and sign-in layouts in Chromium using labeled sample records at desktop and 365px widths. The final beta sign-in control uses Google's supplied image. Verified the disclosure expands to show the deletion conditions.
- A migration rehearsal on a copy of the local SQLite database preserved one mission, four requirements, 32 events and 13 observations from revision 004 to 006. Integrity and foreign key checks passed.
- Parsed the Compose override and checked which service receives the identity settings. A real Compose deployment and TLS edge remain unverified. Read [the staging gate](BETA.md) before configuring hosting.

## v0.4 · 20 December 2026

- Four overdue local checks resumed after restart. PyPI returned HTTP 304 for DuckDB, NumPy, pandas and PyArrow. The scheduler reported zero outstanding jobs, zero expired claims and zero issues. The local SQLite app was moved to a transient systemd user service. The health endpoint reported an online worker and database.
- A fresh private PostgreSQL 16.2 cluster ran both SQL bootstraps, the owner migration, web policy installation and the restricted ASGI factory. All 69 tests passed with PostgreSQL enabled. The seven additional integration cases use disposable databases. SQLite-specific fixtures continue to run on SQLite.
- Access tests covered unfiltered private reads, denied writes, pooled connections with simultaneous identities, expiry, revocation during an open event stream, shared scheduling, a three-session publishing workflow, aliases, evidence reports, ranking parity and withdrawal. The tests use synthetic observations and accounts.
- Parsed the Compose definition and checked the role mapping, environment overrides and loopback port. Docker and Podman were unavailable. The Compose stack, a live volume upgrade and network password authentication remain untested. See [PostgreSQL setup](POSTGRES.md).

## v0.3 · Live checks

The first worker pass returned HTTP 200 for DuckDB, NumPy, pandas and PyArrow. Opening the four-node Three.js patrol reused all four checks. The mission page and the 3D terminal agreed on the ARM64 blocker. After the cache window elapsed, all four conditional requests returned HTTP 304. A live HTTP client received a committed event ID from the mission stream. The local inbox correctly remained empty.

| Recorded version | CPython 3.15.0 ARM64 | 3.15.0 x64 | 3.14.0 ARM64 | 3.14.0 x64 |
| --- | --- | --- | --- | --- |
| DuckDB 2.0.1 | Match | Match | Match | Match |
| NumPy 2.5.5 | Match | Match | Match | Match |
| pandas 3.1.2 | Match | Match | Match | Match |
| PyArrow 26.0.1 | No match | Match | No match | Match |

All targets use Windows. Snapshot taken 19 December 2026 UTC. This is metadata evidence, not an install or build test. Reopen the mission for current results. The earlier 24-project research sample was also parsed offline against each of the four targets.

## v0.3 · Tests and recovery

- The application suite passed 62 tests using SQLite and passed the same suite with PostgreSQL 16.2 for the relational fixtures. The SQLite backup and isolated replay always use SQLite. The original Day 1 suite passed seven tests separately.
- A synthetic load exercise used 100 independent workspaces watching the same package. Eight concurrent claim attempts at each of three simulated check times yielded one successful claim each time. A baseline, changed result and successful confirmation produced three observations and 100 separate notices. Duplicate completions were rejected. This measures correctness under one controlled workload. It does not establish hosting capacity.
- Three synthetic sessions exercised creation, approval, follow, private edits, feed visibility, isolated inboxes, withdrawal and revocation. Separate synthetic fixtures tested ranking thresholds and invalidation. There are no real pilot users or votes in the distribution.
- The SQLite recovery drill restored the four-project watch into a new file. A PostgreSQL custom-format dump restored two synthetic missions, six observations, six recorded changes, one grouped notice and zero credentials to a fresh test database. Alembic metadata comparison showed no PostgreSQL differences. The supplied database initialization script ran successfully with a non-superuser application role for migrations and replay.
- Desktop and phone-width browser checks covered the mission flow, comparison, public directory empty state, replay labels, real patrol and terminal. Server and API tests cover additional screens. Docker Compose was parsed and its database init SQL exercised. At v0.3 the container stack and Windows launcher had not been run here.

## Boundaries

The web listener is loopback only. The optional pilot uses operator-issued codes. Public copies are visible within that pilot after review. The default launch is the trusted local workspace. No external email, public hosting, paid infrastructure or automated invitations. Do not publish the service as configured. See [pilot guidance](PILOT.md) for the external deployment work. Product demand and willingness to pay are still unverified.

If the process is stopped with an open activity stream, Uvicorn may cancel the stream after the graceful shutdown timeout. Reopen the page after restart to reconnect. A claim interrupted during a fetch can take up to 75 seconds to become eligible again.

