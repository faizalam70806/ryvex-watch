# Ryvex Watch
**Founder decision brief · 20 December 2026 IST · Research and design only**

## 01 / What to build first

**Run a one-week test of a shared Python upgrade watch.** A release lead chooses the packages blocking an upgrade and the target computer. Ryvex follows public package metadata, shows which prebuilt files are still missing, and sends one message when the last blocker clears. Anyone can inspect a public watch, subscribe or copy it with different requirements.

The decision you help someone make is **“Is it worth rerunning our build today?”** A wheel is a prebuilt Python package. Seeing one with matching metadata is evidence that one installation hurdle may be gone. A passing build still requires the user's own tests.

Start with people who regularly ship a Python desktop tool, maintain a cross-platform library or prepare a shared Python lab image. Interview Windows ARM64 maintainers first, with x64 as the comparison. One person waiting on one package may never return. A lead responsible for several environments has a better reason to keep a watch running.

Preserve the Ryvex network idea. Each crawler is a named, versioned set of rules running on a common scheduler. A group shares one result and a history. Hundreds of followers add no fetches. Save generic websites, third-party worker nodes and paid infrastructure expansion for evidence of repeat demand.

**Decision today** — spend 21 hours testing the need. Reserve the rest of the 45 days until users demonstrate that an alert changes what they do. The best fallback is a free report or an integration with an existing tool.

## 02 / Research and evidence

### What the reference platforms demonstrate

| Reference | Observable public experience | Lesson for Ryvex |
|---|---|---|
| [CrawlScan](https://crawlscan.fun/) | Its indexed changelog describes submitting a token address, grouping linked wallets, reviewing outcome history and subscribing through a bot. It advertises holder privileges and social replies. | Start with a specific question and return a portable evidence link. Preserve misses and corrections alongside successes. Let users subscribe at the point of discovery. |
| [Crawlnet](https://crawlnets.network/) | Indexed public views show named crawlers, timestamped source rows, a spawn action and sections for the model and treasury. Its messaging describes browser collection, deduplication and model training. | Give a crawler identity and show which public input changed. Keep participation useful through curation and issue reports. A busy terminal cannot establish accuracy. |

Direct retrieval returned a JavaScript loader for the first site and failed for the second. The comparison uses indexed first-party material, including [CrawlScan’s additional public page](https://crawlscan.fun/?verify=1) and [Crawlnet’s www page](https://www.crawlnets.network/). No signed-in, payment or wallet flows were tested. Described pipelines are product claims. Worker distribution, actual throughput, training, active members, accuracy, payouts and retention remain unverified. No source code or visual design was reused.

### Competitive pressure

- **Generic monitoring already has a low price ceiling.** [changedetection.io](https://changedetection.io/) advertises hosting at $8.99 a month and browser support. [Distill](https://distill.io/pricing/) offers local and cloud monitors, history and shared watchlists. [Visualping](https://visualping.io/pricing) targets teams. A customizable website poller would need to compete on reliability, browser cost and integrations immediately.
- **Release notices are easy to substitute.** [GitHub](https://docs.github.com/en/repositories/releasing-projects-on-github/about-releases) supports release notifications. [Release Alert](https://releasealert.dev/) covers registries including PyPI. [Dependabot](https://docs.github.com/en/code-security/concepts/supply-chain-security/dependabot-version-updates) proposes version changes. [Thirdwatch](https://thirdwatch.dev/blog/monitor-python-package-versions) describes explicit PyPI checks. A new release alone rarely justifies another inbox.
- **Wheelgap is the strongest objection.** Its [CLI and GitHub Action](https://github.com/wheelgap/wheelgap) check dependencies and targets, its [tracker](https://wheelgap.github.io/tracker/) covers multiple platforms, and its [dropped-platform feed](https://wheelgap.github.io/tracker/drops/) already waits before reporting missing wheels. It also supports community work. Ryvex's proposed advantage is a hosted, shareable decision about a chosen group becoming ready, including people outside the repository. A scheduled Wheelgap job plus email might serve them just as well. Compare both in the pilot.
- **Founder fit matters.** Your [D365FO work](https://github.com/faizalam70806/D365FO-Vendor-Delivery-Management) and [simulation work](https://github.com/faizalam70806/saltcliff-open) suggest credible directions for business tooling and visual explanations. A [recent Dynamics discussion](https://www.reddit.com/r/Dynamics365/comments/1yjuok9/how_do_you_handle_microsofts_regular_fo_updates/) and [RSAT support question](https://community.dynamics.com/forums/thread/details/?threadid=ac423bde-6f28-49b8-9b8b-3677222ff29a) show why precise scope matters. [Microsoft's table](https://learn.microsoft.com/en-us/dynamics365/fin-ops-core/fin-ops/get-started/removed-deprecated-features-platform-updates) even identifies the deployment option. But the [previously indexed repository](https://github.com/MicrosoftDocs/dynamics-365-unified-operations-public) and path-history requests returned 404 during this review. The [existing tracker](https://erp.erpkiss.com/references/d365fo-feature-change-tracker) also covers feature state. Revisit if a current, permitted feed and two willing partners emerge.

### Where people are already asking

| Community evidence | Problem it supports | What it cannot prove |
|---|---|---|
| [Python core discussion, December 2026](https://discuss.python.org/t/stats-on-python-3-15-support-on-pypi/110477) and [r/Python adoption discussion](https://www.reddit.com/r/Python/comments/1xbfbte/how_much_time_to_wait_before_adopting_a_new/) | Maintainers measure ecosystem readiness and developers weigh upgrade timing. | That a team wants a hosted account or would pay. |
| [PyTorch Windows ARM64 issue](https://github.com/pytorch/pytorch/issues/195033) and [Numba discussion](https://github.com/numba/numba/issues/10066) | An issue closing or a main package shipping can leave a particular target or dependency unresolved. | Today's status of those packages. Use the current registry for that. |
| [pip user report](https://github.com/pypa/pip/issues/10784) and [Python packaging guidance](https://packaging.python.org/en/latest/guides/dropping-older-python-versions/) | Users can miss why a newer release was skipped. The Python version constraint is separate from the file tag. | That a wheel will install or that all runtime dependencies work. |

These are qualitative signals, with selection bias. No customer interviews, sales, retention cohorts or addressable-market estimates are claimed.

### What changed in a sample of 24 projects

I requested **24 public PyPI Index JSON records** once each, between 21:30:35 and 21:31:00 UTC on 19 December, 20 December in India. Only metadata was read. The sample deliberately mixes native libraries, web packages and controls. It is not representative of PyPI or all developers. See [the 552-row evidence file](pypi-sample.csv) and [Index API](https://docs.pypi.org/api/index-api/).

| Standard interpreter | Windows x64, latest matched | Windows ARM64, latest matched |
|---|---:|---:|
| CPython 3.14.0 | 23 / 24 | 20 / 24 |
| CPython 3.15.0 | 23 / 24 | 18 / 24 |

For CPython 3.15.0 on ARM64 the six unmatched projects were grpcio, llvmlite, numba, psycopg-binary, pyarrow and pygame. The sample includes unrelated packages for comparison. It is not a recommended install list. CPU architecture materially changed the answer for the same project set.

- **A useful positive.** DuckDB 1.5.6 had no matching 3.15 ARM64 wheel in this snapshot. Version 2.0.0 supplied `duckdb-2.0.0-cp312-abi3-win_arm64.whl`. A naive filename search for “315” would miss this stable-ABI file. A user constrained to 1.x should never receive a 2.x success. [Registry record](https://pypi.org/simple/duckdb/) and [tag specification](https://packaging.python.org/en/latest/specifications/platform-compatibility-tags/).
- **An alert to suppress.** The first matching 3.15 ARM64 file for [lxml 6.2.1](https://pypi.org/project/lxml/6.2.1/) arrived roughly 638 minutes after that version's first retained file. A release-time failure notice would have been premature.
- **An argument against daily use.** Across 133 retained stable versions from 19 projects since 20 September UTC, 100 advanced the running highest version after each project's first observation. Those advances occurred on 52 UTC dates. Just **four** changed 3.15 ARM64 match status, across DuckDB, pydantic-core and cryptography. The x64 comparison had three. A full-stack change could be rarer still. The sample supports testing a quiet utility. It weakens a daily social-feed thesis.

**Reproduction notes.** Normalize project names. Parse wheel and standard source filenames with Python packaging utilities. Exclude prereleases, dev releases and yanked files. Use the greatest retained stable PEP 440 version for the table, even if it lacks the required file. Intersect wheel tags with explicit standard CPython and compatible tags for each target and apply file-level Requires-Python when present. Missing metadata was treated as unconstrained in this exploratory count. Production should flag uncertainty. For history, keep versions whose first retained file falls on or after 20 September 2026 UTC plus the highest stable version for each project. Sort by that first upload, ignore backfills below the running maximum and compare final observed match states. Lag uses first matching upload minus first retained upload in minutes. [Packaging tags](https://packaging.pypa.io/en/stable/tags.html) and [yanking semantics](https://packaging.python.org/en/latest/specifications/file-yanking/).

This reconstructs history from current files. Deleted files, later yanks, cache visibility and old metadata can distort it. It does not reconstruct actual alerts or test installation. The sample is reproducible in method, while today's registry may differ. The CSV includes source serials.

## 03 / Ten options under one budget

Scores are founder judgments, not customer data. Five is favorable on every axis. **Use** is practical value, **Gap** is room despite competition, **Ret** is recurring use, **Build** is feasibility, **Cost** rewards low spend, **Scale** rewards reusable work, **Comm** is participation, **Pay** is buyer potential, **Grow** is organic distribution and **Solo** includes support burden. Weights in that order are 16, 9, 12, 13, 7, 6, 8, 9, 7 and 13 percent. Total = sum of score × weight divided by five.

| Concept | Use | Gap | Ret | Build | Cost | Scale | Comm | Pay | Grow | Solo | /100 |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| Python upgrade | 5 | 2 | 3 | 5 | 5 | 5 | 4 | 3 | 4 | 5 | **83.2** |
| D365 F&O | 5 | 3 | 3 | 2 | 4 | 5 | 3 | 5 | 3 | 3 | **71.2** |
| Internships | 5 | 1 | 5 | 3 | 3 | 3 | 5 | 2 | 5 | 3 | **71.8** |
| Scholarships | 5 | 3 | 3 | 2 | 3 | 3 | 5 | 2 | 5 | 2 | **65.4** |
| First issue | 4 | 2 | 4 | 4 | 4 | 3 | 5 | 2 | 5 | 4 | **74.6** |
| Model sunsets | 5 | 1 | 4 | 3 | 4 | 4 | 3 | 4 | 4 | 3 | **71** |
| Paper to code | 4 | 2 | 4 | 4 | 4 | 4 | 5 | 2 | 4 | 4 | **74.4** |
| DAO votes | 4 | 2 | 5 | 2 | 2 | 3 | 4 | 4 | 4 | 2 | **64.4** |
| Price baskets | 4 | 1 | 4 | 2 | 2 | 2 | 4 | 3 | 5 | 2 | **58.6** |
| API contracts | 4 | 1 | 4 | 3 | 3 | 3 | 3 | 4 | 3 | 3 | **63.8** |

| Product and recurring action | Who shares or pays | Main alternative and limiting factor |
|---|---|---|
| Python upgrade watch. Retry when a chosen package group has matching wheels. | Maintainers share a migration page. Release leads may pay for coordination. | [Wheelgap](https://wheelgap.github.io/tracker/) and CI are strong free substitutes. Quiet between migrations. |
| D365 F&O changes. Route changed removal dates by deployment and module. | Partners reuse a review checklist across clients. | [Release planner](https://releaseplans.microsoft.com/) and [ERP KISS](https://erp.erpkiss.com/references/d365fo-feature-change-tracker). Source permission and false impact claims are critical. |
| India internship reopening monitor. Distinguish a genuinely reopened listing from a repost by stable requisition ID. | Placement cells sponsor private cohorts. Students share eligible roles. | [India Tech Internships Tracker](https://github.com/Sarthzk/internship-tracker) already provides alerts. Needs employer-approved feeds and stale-listing review. |
| Scholarship revision log. Show exactly which eligibility or deadline field changed. | Campus counselors distribute regional lists. | [Buddy4Study](https://www.buddy4study.com/article/mastering-scholarship-applications-on-buddy4study). Seasonal, multilingual notices require human review. |
| First issue availability. Withdraw an opportunity when a linked change appears and invite maintainer confirmation. | Open-source clubs curate onboarding queues. Sponsored cohorts could pay. | [gfi-finder](https://github.com/mojotx/gfi-finder) already checks activity. Assignment norms vary. Claim races can harm maintainers. |
| Model sunset calendar. Notify maintainers when a retirement date moves for their exact provider model. | Agencies share migration schedules across clients. | [ModelClock](https://model-clock.com/) and [deprecation feeds](https://deprecations.info/). Provider documentation permissions and fast competition. |
| Paper to code. Match a followed paper to the first author-linked implementation or dataset. | Lab groups publish reproducibility collections. | [Semantic Scholar](https://webflow.semanticscholar.org/faq/research-feed-alert) handles paper alerts. Identity matching and sparse links demand moderation. |
| DAO vote amendments. Compare changed proposal text, voting window and linked execution references. | Delegates publish watchlists. Governance teams might pay. | [Snapshot](https://snapshot.org/) and governance forums. Impersonation, financial exposure and chain-specific interpretation raise support costs. |
| Price baskets. Notify only when a complete parts list falls below a delivered-cost threshold. | Builders share baskets. Disclosed referrals could fund access. | [Keepa](https://keepa.com/) and [camelcamelcamel](https://izer.camelcamelcamel.com/). Retail licenses, local stock and shipping rules dominate. |
| API contract watch. Detect a removed endpoint or newly required field in vendor-published specifications. | Integration agencies share affected API collections. | [oasdiff](https://www.oasdiff.com/) and CI. Public specifications often lag deployments. |

**Why the ranking could be wrong.** Giving Python repeat use 1, payment 1 and usefulness 4 instead of 3, 3 and 5 reduces it to 71.6. First issues and paper-to-code would then lead. Treat this as a decision about what to test first. If repeat engagement is a hard requirement, pilot a maintainer-approved contributor queue with one campus club before investing in a general network.


## 04 / Product specification

**Promise** — “Tell our group when the packages on this list have wheels for this target. Show us the files so we can decide whether to test.”

A **mission** is the user's saved question. A **crawler** is the scheduled identity carrying it out. A **check** is one observation of a source. A **discovery** is a confirmed answer change. Following a mission does not create a new crawler. These distinctions prevent inflated activity numbers.

### Three journeys

1. **A visitor arrives from a project discussion.** Open a public mission without signing in. Read target, last successful check and remaining gaps. Expand one project to see the exact file or missing tag and follow its PyPI link. Sign in only to follow, copy or save.
2. **A maintainer creates a private mission.** Choose a template or blank list. Name it, select an exact standard CPython target and Windows architecture, and enter up to 25 public names. Optional constraints are an exact version or simple upper and lower bounds. Preview normalized names, invalid entries, matching files and what will trigger a message. Save privately, then explicitly publish a sanitized copy if wanted.
3. **A lab lead forks a public mission.** Change ARM64 to x64 and omit optional projects. Preview how that changes the answer. Follow the new revision. When the last gap closes, open the supporting evidence and choose “Retried build”, “Still blocked” or “Irrelevant”. A failed test can coexist with correct wheel evidence.

**Worked example from the sample.** Select numpy, pandas, duckdb and pyarrow on CPython 3.15.0, Windows ARM64. Three of four latest versions match. Pyarrow lacks a match. The same list on x64 yields four of four. Changing the target creates a new baseline. It must never generate a “new wheel published” event.

### What the beta does

| Surface | Behavior and acceptance condition |
|---|---|
| Builder | Approved catalog with public project names only. Reject URL, path, token, archive, dependency file and arbitrary expression inputs. Preview the exact rule. Save creates an immutable revision with a baseline and zero external alerts. |
| Mission profile | Name, stable crawler glyph, curator alias, rule revision, targets, package count, gaps, last success, next check window and source links. Show “never checked”, “checking”, “current”, “partial” and “stale” distinctly. |
| Private and public | Single-owner private by default. Publish an independent copy after reviewing every field. Strip recipients, notes, account identity and private lineage. Members can copy public rules without importing followers. Unpublishing disables public links, revokes follows and purges indexes. Previously copied public rules can remain with their owners. Explain that before publishing. |
| Discover and search | Public confirmed changes only, grouped by package, release and target. Filter by name, target, event type, date, status and curator. Rank by freshness and relevance. Zero results explain coverage. A public directory request never evaluates a hidden mission. |
| Follow | Pin a rule revision. Creator edits produce a new revision and a review prompt. Users explicitly adopt it or keep the old rule while supported. Mute, unfollow and delete are separate. No public follower identities. |
| Evidence and history | Immutable before/after links, target, accepted constraint, release, file name, tag, Python restriction, yanked state, upstream serial, observed time, rule version and source. Missing matches show the rejected alternatives and reason. Corrections link to the old entry. Distinguish source upload time from Ryvex observation time. |
| Delivery | In-app changes first. Optional verified email defaults to a digest only when something changed. Opt into prompt last-gap alerts, quiet hours and a time zone. One combined notice for overlapping follows. One-click unsubscribe, bounce suppression and an audit of provider acceptance. |
| Trust | Separate “Evidence is wrong” from “My build failed”. Offer a reason and optional public source link after review. Preserve the original and display confirmed corrections. Only verified members can submit feedback. No direct messages, external profile links, comments or arbitrary HTML in beta. |

### Exact meaning of a match

- Select the **highest in-range, non-yanked stable release** for each required project, including releases with only source files. Do not silently select an older release that works. A pinned version outside availability remains visible as blocked or withdrawn.
- A file qualifies if its wheel tags intersect the approved interpreter, ABI and OS tag set and its Python constraint permits the exact selected runtime. Include universal and stable-ABI wheels. An absent constraint is marked undeclared. Ambiguous or malformed records that could affect the outcome require review. Explain any divergence from the exploratory sample.
- Report **matching wheel**, **waiting for files**, **no matching wheel observed**, **Python version excluded**, **withdrawn** or **unknown**. No operating system, import, source-build, dependency resolution, security or runtime guarantee. In particular, a pure Python wrapper may require a separately distributed native runtime. List that runtime explicitly.
- After a fresh baseline, recompute when any required source changes. Require every project to have current successful evidence before announcing all matched. Confirm a positive with a second observation at least 30 minutes later. Hold a newly missing wheel for 24 hours and two successes. A newer version cancels the pending transition. Label a yank separately and suppress stale successes immediately. An outage or parse error means unknown. Send a correction if earlier evidence is invalidated.
- Show all version changes in history, with last-gap notifications as the default. Re-alert only after a confirmed exit and re-entry. No digest for an empty period. A user can end or pause a completed migration.

### Community and incentives

Start with three founder-curated missions labeled as such. Suggested topics are Windows scientific computing, Python game development and a small API server. Manually review whether the listed packages are meaningful together. No synthetic user accounts or seeded endorsements.

Allow useful forks to credit a public parent. Show the curator's source coverage, unresolved reports and correction history. Later, a monthly leaderboard can rank public curators by distinct verified non-owner members who marked a confirmed discovery useful, at most once per member per curator per month. Require five independent responses and a minimum of two discoveries. Publish denominators and ties, remove invalid votes and exclude demo, staff and self-activity. Keep the board hidden until several curators qualify. No rewards per fetch, vote or follower.

Cap new accounts at three missions, one public proposal per day and five reports per day. Deduplicate identical public rules, review first publication, rate-limit by account and network, provide block/report controls and preserve a short moderator audit trail. Do not let voting change registry facts.

**Retention** comes from waiting for a blocker, revisiting evidence before a release, and reusing a mission for the next upgrade. A daily session makes sense only during active migration or for someone managing many releases. Measure actions following real changes and re-use after a migration. Recommendations should come from sharing a precise reproduction of a blocker in a ticket or classroom instructions.

## 05 / Visual direction

![Ryvex Watch desktop and mobile concept, a labeled PyPI sample with an illustrative crawler](design-concept.png)

**Design study only.** The illustration and layout are generated. The count and four listed project results come from the attached snapshot. Drawn nodes illustrate a concept, not actual workers or check events. Before implementation, change the heading to **“18 of 24 projects have a matching wheel”**, expose the exact Python patch version and timestamp, and place the six missing projects before the artwork on small screens.

### A network with a purpose

- **Mission view.** One continuous work surface with target and follow action at the top, remaining blockers on the left and a collapsible network on the right. Selecting a row isolates its node and opens the matching evidence. Desktop uses a side panel, mobile uses an inline detail page with a stable back position.
- **Network view.** A PyPI source connects to project nodes, which connect to visible missions. One shared project remains one node across missions. Select a project to see all authorized dependent missions. “Why no match?” opens a comparison of required and observed tags. Public mode includes only public edges. Never show total private fan-out or private cache activity.
- **Identity and motion.** The crawler is an original six-legged ceramic inspection robot. Derive shell markings from the public mission ID. In Three.js an articulated body plants its feet on the selected route, turns its optic when a job starts and folds its legs on completion. One short pulse follows a committed observation. Retries pause the crawler. No looping scans or invented movement during idle periods.
- **Terminal.** A chronological, copyable event list reads timestamp, mission, project, operation, disposition and evidence link from authorized committed rows. Separate operational checks from discoveries. Default to discoveries. Pause scrolling while the reader selects text. Display a disconnected banner and last confirmed time on loss of connection.
- **Public discovery.** Show newest confirmed changes with old and new states, source and follow action. Group identical transitions. Crawler profiles include rules and change history. The leaderboard is a secondary community view and never the landing page.

### Proposed design system and constraints

Graphite navy #0B1320, raised surface #142032, ivory #F6F2EB, muted steel #B3C6D3, mint #95EDBA, amber #FFC56E. Use a check plus label for matches, a hollow diamond for gaps and a clock for stale. Try Space Grotesk headings, Source Sans 3 body and IBM Plex Mono evidence. Use an 8 px spacing rhythm, fine dividers, 44 px controls, 16 px body text and no text over moving objects.

Keep the full list usable without WebGL or JavaScript. At 360 px stack the title, status, missing rows and follow action. Make 3D opt-in on mobile. Desktop loads it after the table, limits the first scene to 50 labeled nodes and aggregates overflow with an accurate count. Aim for 30 fps at reduced resolution, suspend when hidden, respect reduced motion and provide keyboard-equivalent navigation. The beta can ship with a static glyph and real event rows. Build Three.js only if people use the relationships to answer a question.

**Data contract** — denominator = distinct required projects in the selected revision. Numerator = current confirmed matches in that revision. Report pending, stale and unknown separately. Last success = latest completed successful source observation, with the oldest required check shown for group freshness. A network activity count is the number of distinct authorized checks in its displayed time window. A discovery count excludes checks with no change. A delivery receipt means provider acceptance unless a delivery event confirms more. Demo records live outside production and are never counted.


## 06 / Architecture and operations

### Start with one deployment and two processes

```text
Browser ─ HTTPS ─ Caddy ─ FastAPI + Jinja templates + small JS modules
                              │                  │
                         PostgreSQL          OIDC provider
                         │    │    │
                       jobs  events  delivery outbox
                         │    │    │
                      Python worker ─ SES
                         │
                  PyPI Index JSON only
                         │
              shared facts by project and serial

PostgreSQL ─ encrypted backups ─ private object storage
```

**Deployment choice.** Linux VM and Docker Compose with reverse proxy, web, worker and PostgreSQL. One Python application, two entry points and one schema. SQLAlchemy, Alembic, HTTPX, packaging, pytest and structured logs fit your Python and SQL background. No model calls, headless browsers, vector database or user-supplied code. Use PostgreSQL text search and indexed filters. No Kubernetes. A named crawler is a rule, never a container per person.

**When to add components.** Start with visible-tab polling every 30–60 seconds on an open mission and conditional HTTP responses. Move to one authenticated Server-Sent Events stream per active tab for real-time, one-way operational updates. Send event IDs, reconnect from the last ID, replay from the database and fall back to a fresh snapshot for expired cursors. Recheck access on replay, disconnect on revocation and bound per-client buffers. Show source freshness separately from stream latency. WebSockets would help only with genuinely bidirectional sessions. Keep Next.js optional until client complexity warrants a second runtime. Add Redis only after profiling shows cross-instance broadcast or queue contention. PostgreSQL remains authoritative.

### Data model

UUID primary keys unless specified. UTC timestamps on every observation. Unique indexes are part of the design. Organization membership can initially consist of one owner.

| Table group | Essential columns and invariants |
|---|---|
| users, identities, sessions | users(id, alias, verified_email, deleted_at), identities(issuer, subject, user_id) unique on issuer and subject, sessions(token_digest, user_id, expires_at, revoked_at). |
| workspaces, members | workspaces(id, owner_id), members(workspace_id, user_id, role) unique pair. Private records carry workspace_id. |
| projects, observations | projects(id, normalized_name unique, etag, last_serial, last_good_at, next_due, disabled). observations(id, project_id, serial, checked_at, http_status, digest, parser_version, result). One record per attempt, link unchanged checks to prior facts. |
| releases, files, targets | releases(project_id, normalized_version), files(release_id, filename, digest, tags, requires_python, yanked, uploaded_at, valid_from_serial, valid_to_serial), targets(id, interpreter, exact_version, abi, os, cpu, policy_version). Retain replaced facts for evidence. |
| missions, revisions, requirements | missions(id, workspace_id, slug, visibility, active_revision, paused_at), revisions(id, mission_id, ordinal, target_id, rule_digest, parent_public_revision), requirements(revision_id, project_id, constraint_text) unique pair. Composite foreign keys prevent workspace mismatches. |
| follows, preferences | follows(user_id, revision_id, channel, muted_until) unique per channel. Preferences store time zone, quiet hours, digest mode and verified endpoint reference. No public endpoint data. |
| evaluations, transitions | evaluations(revision_id, project_id, observation_id, state, reason, evidence_json, policy_version). transitions(revision_id, sequence, old_state, new_state, evidence_ids, confirmed_at, correction_of) unique revision and sequence. Keep a materialized current state. |
| jobs, deliveries | jobs(kind, key, due_at, lease_until, claim_token, attempts) unique pending work key. deliveries(transition_id, recipient_id, channel, status, next_try, provider_id) unique transition, recipient and channel. Record grouped notification keys separately. |
| feedback, moderation, audit | feedback(user_id, transition_id, reason, verdict) unique member and event. Moderation actions carry actor, subject, reason and timestamp. Export only approved public projections. |

Index jobs on due time for runnable rows, requirements on project and revision for reverse lookup, transitions on revision and descending sequence, follows on revision and user. Store small normalized diffs and file evidence. Avoid retaining an index response for every check.

### API surface

Version the JSON endpoints under `/v1`. HTML and API handlers invoke the same authorization and domain functions. Use opaque cursor pagination, bounded limits, consistent error codes, request IDs and creation idempotency keys.

| Endpoints | Contract |
|---|---|
| GET /public/missions, /public/discoveries, /public/missions/{slug} | Anonymous sanitized projections only. Query by project, architecture, Python, status and cursor. Return freshness, provenance and revision. |
| POST /previews, POST /missions, POST /missions/{id}/revisions | Validate the approved catalog and rule. Preview uses cached facts only. Return pending on an unobserved source. Save in a transaction. Require the previous revision for edits and return conflict on stale edits. |
| POST /missions/{id}/publish, /fork, /pause | Publish a separate reviewed copy, fork allowed public inputs or stop scheduling. Only the owner can change visibility. |
| PUT or DELETE /revisions/{id}/follow, GET /me/inbox | Idempotent personal subscriptions. Verify endpoint control. On unfollow cancel pending deliveries before the next send. |
| GET /missions/{id}/history, /transitions/{id}, /events | Authorize on every request. Include bounded evidence and source links. Events support cursor recovery. |
| POST /transitions/{id}/feedback, DELETE /me | Rate-limit and audit reports. Account deletion revokes sessions, cancels subscriptions, removes personal data and schedules public-copy withdrawal. |

### Fetch once, then evaluate many rules

1. **Schedule.** Canonicalize a reviewed public project name once, collapsing punctuation and case. Four ordinary checks per day with deterministic jitter. No checks for projects without active demand. A scheduler upserts one job per project and due slot. Followers never choose a more aggressive cadence.
2. **Claim.** Workers claim a small batch with [PostgreSQL SKIP LOCKED](https://www.postgresql.org/docs/current/sql-select.html), set a short renewable lease and commit before I/O. Jobs retry after expiry. A conditional completion checks the claim token and source serial to prevent a late response overwriting fresher facts.
3. **Fetch.** Request the [PyPI Index API](https://docs.pypi.org/api/index-api/) on a fixed origin, JSON only, with contact user agent, conditional ETag and compression. Respect [API guidance](https://docs.pypi.org/api/), [terms](https://policies.python.org/pypi.org/Terms-of-Service/) and [acceptable use](https://policies.python.org/pypi.org/Acceptable-Use-Policy/). Stagger requests, initially at most one per second across the service, concurrency two. This is Ryvex's ceiling. Back off further on source instructions. Never evade restrictions or rotate identities.
4. **Classify.** A 304 refreshes successful observation time, leaving evidence intact. A 200 must pass size, structure, name and serial checks. Hash sorted relevant fields, excluding presentation noise. Same hash produces no release event. Handle added files, later yanks, removed files and changed restrictions even for the same release. A 404 enters review, never an automatic mass deletion. Unexpected schemas freeze the last good facts.
5. **Evaluate.** Compute once per changed project, normalized constraint, target and evaluator version, then join active revisions. Lock each affected revision briefly, recompute from current facts, allocate a transition sequence and append event and outbox rows atomically. Revisit pending confirmations even after a 304. Coalesce bursts and cap per-job fan-out. A rule or parser upgrade gets a new baseline with an explicit audit entry.
6. **Notify.** A separate delivery loop claims committed outbox rows. Recheck access, consent and the current result before sending. Group events by user and evidence within a short window. Record attempts and provider IDs. Retry transient failures with jitter. A timeout after provider acceptance can still duplicate email. Quarantine uncertain sends for reconciliation. Avoid claiming exactly-once delivery.
7. **Recover.** Honor Retry-After. On transient faults retry after roughly 1, 5, 30 and 120 minutes with jitter and an origin-wide cooldown on repeated errors. Never retry a denied request blindly. Dead-letter exhausted jobs. Mark a project stale after two missed normal intervals. A stale row cannot produce an all-clear. Rebaseline after extended outages with an explicit coverage gap.

### Isolation and abuse controls

- Use one maintained [OpenID Connect integration](https://developers.google.com/identity/openid-connect/openid-connect) with authorization code flow, PKCE, state and nonce. Validate signature, issuer, audience and expiry through a supported library. Key identity by issuer and subject. Use short, revocable server-side sessions, rotated Secure, HttpOnly, SameSite cookies, CSRF protection and verified email consent. Follow [OWASP OAuth guidance](https://cheatsheetseries.owasp.org/cheatsheets/OAuth2_Cheat_Sheet.html).
- [PostgreSQL row security](https://www.postgresql.org/docs/current/ddl-rowsecurity.html) with a non-owner, non-bypass app role, forced policies and transaction-local user context. Scope all reads, writes, searches and event streams. Never trust a client workspace ID. Use a separate migration owner, source-only ingestion role and narrow evaluation and delivery roles. Test pooled connections switching tenants. Public endpoints use a distinct projection. Never cache private responses in a shared CDN.
- Restrict outbound fetches to the exact approved HTTPS origin and generated paths. Disable redirects, reject unsafe network destinations, use egress controls, timeouts and compressed and decoded size limits. Start around 8 MiB compressed and 32 MiB decoded, review larger projects manually. Never follow metadata links server-side, download wheels, run builds or accept user code. See [OWASP SSRF prevention](https://cheatsheetseries.owasp.org/cheatsheets/Server_Side_Request_Forgery_Prevention_Cheat_Sheet.html).
- Encrypt backups, restrict DB access, protect credentials outside source control, escape all upstream/user text and set a restrictive content security policy. No secrets or email in query logs. Private lists can reveal a team's stack. Keep private activity out of public traces, counts, search, timing displays and suggestions. Explain that PyPI still sees project requests.
- Proposed retention is 14 days for operational logs, 30 days for raw check metadata, 90 days for beta evidence and up to 30 days for encrypted backups. Retain minimal source facts needed for an active baseline. Deletion removes live access immediately and must be reapplied after restores. Publish privacy, attribution, abuse contact and deletion terms before opening registration.
- Initial limits are 60 anonymous read requests per minute per IP, 10 previews per minute per account, one active event stream per tab with an account cap, and no user-triggered upstream fetch. Adjust for classroom networks using observed false blocks. Add a source kill switch and an outbound email kill switch.

### Operations and thresholds

Monitor oldest runnable job, source freshness, 304 share, response size, 429s, unknown states, event deduplication, delivery age, bounces, opt-outs, database disk and restore age. Use structured logs with correlation IDs and an independent uptime check. Proposed beta objectives are 95% of scheduled checks within 30 minutes of due time and 95% of committed notices queued to the provider within 10 minutes outside quiet hours. These are goals, not measured service levels.

Alert on repeated 429s, a dead worker heartbeat, database disk above 75%, or any failed backup. Pause a failing parser before replay. Split out a worker if p95 queue lag persists above 15 minutes after tuning. Split the database if memory or I/O pressure affects reads. Add high availability only when paid commitments justify it.

## 07 / Monthly operating model

USD list prices reviewed 20 December 2026 IST. [DigitalOcean Basic Droplets](https://www.digitalocean.com/pricing/droplets) list $12 for 1 vCPU, 2 GiB RAM and 50 GiB SSD, $24 for 2 vCPUs, 4 GiB and 80 GiB, and $48 for 4 vCPUs, 8 GiB and 160 GiB. [Spaces Standard](https://docs.digitalocean.com/products/spaces/details/pricing/) starts at $5 for 250 GiB and includes 1,024 GiB outbound. [Amazon SES à la carte](https://aws.amazon.com/ses/pricing/) lists $0.10 per 1,000 outbound messages plus attachment data. Use links only. [Production access](https://docs.aws.amazon.com/ses/latest/dg/request-production-access.html) and verified sending identity are launch dependencies for public email.

| Monthly active users | Project references | Distinct projects | Normal checks per 30 days | VM layout | Compute | Storage | Email | Total |
|---:|---:|---:|---:|---|---:|---:|---:|---:|
| 100 | 3,600 | 100 | 12,000 | One 2 GiB host | $12 | $5 | $0.10 | **$17.10** |
| 1,000 | 36,000 | 500 | 60,000 | One 4 GiB host | $24 | $5 | $1 | **$30** |
| 10,000 | 360,000 | 2,000 | 240,000 | 4 GiB web, 4 GiB worker, 8 GiB DB | $96 | $5 | $10 | **$111** |

**Assumptions and arithmetic**

- Three followed missions per user × twelve project references each. Distinct catalog sizes are scenario assumptions. Project overlap determines cost. With 10,000 users, 360,000 references checked independently four times daily would imply 43.2 million monthly checks. Sharing reduces that scenario to 240,000 before confirmations and retries.
- Reserve 20% extra requests. At the largest tier that is 288,000 a month, averaging 0.111 per second. At one request per second, 2,000 distinct projects take about 33 minutes for a sweep. Smooth those checks across six hours. At four checks daily and 20% overhead, 18,000 distinct projects would exhaust that ceiling before downtime. Freeze catalog growth earlier.
- The sample transferred about 9.45 MB of compressed content across 24 initial responses. Budget 0.5 MB per full response, assume 10% full and 90% unchanged with roughly 1 KB responses. That gives about 14.7 GB inbound monthly at the highest tier with reserve. Even if every check returned a full body it would be about 144 GB. Measure the actual hit rate.
- Ten outbound emails per active account per month in aggregate, including sign-in related mail and digests. Formula = users × 10 × $0.10 / 1,000. Daily mail to every 10,000-user account would cost $30 monthly, taking the largest scenario to $131. Prefer relevance over volume.
- Assume 20% daily activity, five 0.5 MB views per active day, giving 150 GB of monthly page transfer at 10,000 users before optional assets. One 2 MB scene per daily visitor adds 120 GB, within the selected web VM's included 4,000 GiB. Cache immutable assets, cap open streams and load test before committing capacity.
- Budget at most 10 GiB per compressed database snapshot with seven daily and four weekly copies, plus at most 100 GiB for incremental recovery files and retained evidence. Monitor actual size. Keep database backups private and separate from the application credentials. No VM snapshot product is included.

**Limits of this estimate.** Capacity is a planning assumption, not benchmarked. It assumes self-managed PostgreSQL, free TLS, no paid identity tier, no paid telemetry, no proxies, no LLM and no paid feeds. It excludes domain registration, taxes, currency conversion, support time, payment processing, independent disaster-recovery provider and high availability. A single VM or single database can fail. Run the first week locally for $0 incremental hosting, then consider a $20 pre-tax monthly ceiling at pilot scale. If email approval is delayed, offer in-app delivery and defer the email promise.


## 08 / Delivery plan

### MVP boundary and backlog

**P0, public beta.** Approved PyPI catalog, four exact Windows targets, simple constraints, one owner per private workspace, versioned missions, public preview and publishing review, follow and fork, status and history, evidence links, in-app inbox, basic filtering, verified email subject to approval, feedback, deletion, isolation, throttles, backups and a public service status. Public reading is available without login. Gate creation by capacity and moderation.

**P1, after evidence of reuse.** Real-time SSE terminal, curated templates, richer notification controls, team membership, acknowledgements, private team history and export. Choose one additional target from real requests. Add an interactive graph only if users struggle to understand shared blockers.

**P2, optional.** Three.js articulated identities, opt-in curator leaderboard, reviewed external integrations and additional approved source adapters. No arbitrary-URL builder, browser farm, private registries, lockfile upload, autonomous purchases, wallet incentives, automatic installation, compatibility certification or generative summaries in this release.

**Beta is complete when** two unrelated users can maintain independent private missions, publish a clean copy, follow that copy and see the same source-linked change. A repeated worker run produces no second notice. A third account cannot recover private names or events. A network failure leaves the last successful result visibly stale. The owner can restore a backup and disable mail. No production deployment was made for this report.

### Seven days to a working prototype

Budget three focused hours per day. Use spare time for interviews and recovery, not extra features. This first prototype is local and single-operator. Keep it off the public internet.

| Day | Work within three hours | Evidence at the end |
|---|---|---|
| 1 | Pick two target maintainers and one lab organizer to interview with consent. Ask about their last blocked upgrade. Select one real list. Run the same list through Wheelgap or their current check. | A documented workaround, target, person responsible and trigger for retesting. |
| 2 | Cache a small approved PyPI sample. Test universal wheels, stable ABI, missing files and Python exclusions. | A reproducible match table with source links. |
| 3 | Add baseline and observation history with a local database. Replay two retained versions and a later file. | A before/after entry with an explicit replay label. |
| 4 | Add a local worker timer, shared project lookup, ETag and a delayed-upload case. | Two overlapping lists cause one fetch for the shared project. |
| 5 | Create one server-rendered list and evidence drawer. Allow a target switch with a fresh baseline. | A tester identifies the blocker and finds the exact file without help. |
| 6 | Generate a grouped inbox entry in a local mail sink. Replay duplicates, stale results and a recovery. | A recorded test proving one notice, no false all-clear and no real email sent. |
| 7 | Compare the flow against Wheelgap plus a reminder with two users. Ask which they would keep and request a second mission. | A go, revise or stop decision, with reasons. |

**Day 7 gate.** Continue if at least two independent people supply real watchlists and at least one describes a specific retry or coordination decision that the existing workflow leaves unresolved. If recruitment is still pending, continue interviews and postpone paid infrastructure. A polished animation is not a substitute for the missing evidence.

### Forty-five calendar days including week one

At 3–4 hours daily the gross budget is 135–180 hours. Plan 120 hours of tasks, leaving 15 hours even at the low end. Include interviews, documentation and operations in the time boxes. Work sequentially.

| Days | Hours | Deliverable and gate |
|---|---:|---|
| 1–7 | 21 | Local prototype and evidence gate above. |
| 8–14 | 18 | Migrations, OIDC, sessions, ownership, row policies, basic private builder. Start sender verification and SES access request if continuing. Prove account isolation before hosting. |
| 15–21 | 19 | Job leases, fan-out, constraints, baseline, delayed confirmation, fault handling and idempotent outbox. Crash and replay tests pass. |
| 22–28 | 18 | Public copy, follow, fork, history, search, responsive tables and inbox. Review first publication manually. Invite a small cohort only after access tests. |
| 29–35 | 18 | Verified email if approved, feedback, abuse controls, privacy notices, deployment and restore drill. Observe pilot changes and compare alternatives. |
| 36–42 | 18 | Test on phones, fix evidence errors, run a modest concurrency test, interview returning and absent testers. Ask for a paid pilot. |
| 43–45 | 8 | Resolve critical defects, publish a dated example and scope statement, open a capped public beta or remain invite-only if a gate fails. |
| Total | 120 | Reserve the remaining time for debugging and support. |

If the schedule slips, cut email while retaining the inbox, then fork conveniences and advanced filters. Preserve access checks, evidence provenance, recovery and opt-out. Keep a clear label on unavailable channels.

### Proposed repository

```text
ryvex-watch/
  app/
    web/           routes, templates, static assets, auth
    domain/        missions, constraints, evaluations, transitions
    sources/       approved PyPI client and schema adapters
    jobs/          scheduler, leases, retries, delivery
    db/            models, policies, queries
    operations/    metrics, moderator tools, health
  migrations/      Alembic and policy changes
  tests/
    fixtures/      small attributed metadata examples and synthetic faults
    unit/          tags, versions, state transitions
    integration/   database, queue, tenant boundaries
    browser/       journeys and responsive accessibility
  docs/            decisions, source policies, incident and restore procedures
  deploy/          Dockerfile, Compose, reverse proxy config
  pyproject.toml
  .env.example     names only
```

### Verification and release

1. **Parser.** Pin representative records and compare against [pip's target options](https://pip.pypa.io/en/stable/cli/pip_download/) on controlled fixtures. Cover exact patch constraints, stable ABI, free-threaded exclusion, universal wheels, source-only, partial yanks, removed versions, invalid metadata, duplicate files, backfilled older versions and a later wheel without a version bump.
2. **State machine.** A first baseline never alerts. A pending gap vanishing at hour 11 sends no regression. A stale project prevents success. A changed target cannot masquerade as a new file. Repeated 304s advance freshness and pending timers. Record corrections without overwriting the old evidence.
3. **Database and workers.** Use real PostgreSQL in CI. Race two workers on the same job. Kill one after claim, after event commit and during delivery. Replay out of order. Simulate a public mission with 1,000 followers and require one upstream request per slot. Confirm bounded delivery backlog and no cross-recipient payloads.
4. **Security and privacy.** Exercise two owners plus anonymous access across direct IDs, search, exports, browser cache, empty states, public copies, event reconnect and deleted accounts. Reject arbitrary hosts, malformed input and excessive responses. Verify unpublishing while a page is open.
5. **Experience.** Check keyboard and screen reader navigation, 360 px and desktop layouts, no WebGL, slow connection and reduced motion. A new visitor must be able to identify the blocker, source and last successful observation within one minute. Test with people unfamiliar with wheel tags.
6. **Release.** CI runs lint, unit and integration tests, builds one pinned image and exercises migrations against a restored test database. Deploy a staging instance with mail sink and isolated data. Back up, run backward-compatible migrations once, start web and worker, check health, then enable public traffic gradually. Roll back to the prior image with compatible schema or restore into a clean instance. Never use destructive migrations as an automatic rollback.
7. **Recovery.** Daily encrypted backups with periodic recovery-file shipping when funded. Start with a 24-hour recovery-point and four-hour recovery-time target. Restore into a clean database before launch and monthly thereafter. If source results look wrong, pause evaluation and outbound notices, preserve raw evidence within policy, replay corrected logic and publish affected corrections.

## 09 / Validation, distribution and revenue

### Experiments with decisions attached

These are proposed thresholds for a small founder pilot, not statistically significant estimates or forecasts. Record denominators including people who decline. Separate real events from replays.

| Question | Method and evidence threshold | If weak |
|---|---|---|
| Is this a repeated problem? | Interview 10 maintainers, release leads or lab admins. Ask to see the last delayed change, how it was checked and who decided to retry. Seek four recent incidents and two real lists. | Change audience before expanding the catalog. |
| Does Ryvex improve on free tools? | Give five people the same target list and a Wheelgap or CI alternative, counterbalance order. Time the decision and check correctness. Seek three who keep the shared watch for a stated reason. | Offer a free report or contribute an integration. Stop the hosted product if the alternative wins. |
| Do people trust the answer? | Manually review the first 30 candidate transitions against source files. Require zero false all-clear events, and record every unknown and missed change. | Disable automatic positives, repair the evaluator and rerun fixtures. |
| Does it change behavior? | Among the first 10 recipients of a real relevant change, seek four who retry, defer with evidence or share the result within seven days. Use a button or interview, never email opens alone. | Reduce noise or change the trigger. If fewer than 10 qualify, extend observation without declaring success. |
| Will they return or recruit? | Of 10 activated owners, seek three who start another mission or review a second real change within 30 days. Track accepted non-owner follows from shared links separately. | Treat the tool as episodic. Try a portable report and test distribution before billing. |
| Will a team pay? | Show five leads a concrete $19/month team offer with deliverables. Seek two written pilot commitments with a start date and one actual paid conversion once deliverable. | No billing integration yet. Record the objection and compare it with the existing workflow. |

The day-45 review may be too early for the later cohorts. A quiet week means insufficient exposure. Do not manufacture “live” activity to complete an experiment.

**Primary measure** — distinct workspaces that report a real retry, defer or handoff prompted by evidence in a rolling 28-day window. Also track activated owners, time to first useful answer, evidence corrections, stale time, users receiving a real change, repeat use among exposed users, and opt-outs. Never optimize for checks per day.

### Acquire the first users under Ryvex

- Publish one reproducible, dated comparison on your GitHub profile or project page. Include the exact target, a small CSV, limitations, a link to Wheelgap and a clear distinction between metadata and test results. The 24-project study is a starting point.
- Ask a university lab or open-source club to choose one migration it is already planning. Offer a private review without requesting its repository or lockfile. Have one owner share the resulting evidence page with a collaborator.
- Join existing packaging discussions only when the data answers the question. Follow each community's current promotion rules, disclose authorship and ask permission for recruitment. Do not open support issues to advertise, scrape contacts or mass-message developers.
- Publish a short Ryvex screen recording using a clearly marked historical replay. Show the changing file, suppressed false alarm and exact retry decision. Invite readers to fork the public list and change one target. Measure visits → evidence views → retained follows → confirmed actions using first-party events.
- If developers already rely on CI, offer the report as a companion link to a migration checklist. If the team lead values a synchronized review more than the crawler, put release ownership and acknowledgement ahead of visual work.

### Price the coordination, keep evidence open

| Plan hypothesis | Proposed scope |
|---|---|
| Free | Browse and follow public missions, three owned missions including private, 25 public project names per mission, in-app and change digest, 30-day user-visible history. |
| Individual, test $5/month | More private lists, multiple target comparisons, custom quiet windows, exports and 90-day history. Launch only if single-user demand appears. |
| Team, test $19/month for five members | Shared private workspace, assignments, acknowledgements, exportable migration records and agreed channels. Add only what committed pilots require. |

Keep source facts, correction notices and basic privacy free. Do not sell private lists, paid rankings or upstream request priority. With a hypothetical 10% reserve for payment costs and refunds, $19 leaves $17.10 before tax, labor and support. One, two and seven such paying teams respectively cover the modeled infrastructure alone. At the largest tier, paying yourself even $300 per month would require 25 teams at that contribution level. These are break-even calculations, not demand forecasts.

### Open assumptions and final recommendation

The target audience, willingness to use Google login, Windows-first focus, exact patch presets, price points, catalog overlap and email cadence need validation. A desktop developer may care much more about Linux containers, a private index or transitive dependencies. Never silently expand what “matched” means. If resolving full environments proves essential, integrate with a trusted user-run CI check before considering server-side execution.

**First action** — show a maintainer the four-project example, then ask them to demonstrate their last blocked migration using their existing tools. If they prefer a scheduled open-source check, believe that result. The strongest outcome for Ryvex may be a small, well-maintained public utility.

