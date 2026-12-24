# Ryvex Watch changelog

## Honest check times · 25 December 2026

- The public site said Kestrel checks every three hours. GitHub started the first four scheduled runs 5 to 9 hours apart, so the site and its README now say "a few times a day". The schedule itself is unchanged.

## Smoother site with an upgrade plan · 23 December 2026

- Paste or open a `requirements.txt`, `pip freeze` output or `pyproject.toml` list on the public site. The browser reads it, says which packages it covers and never uploads it.
- Added "What to change". It names the first version of each package that has a wheel and stays that way in every later release, says when to wait, and copies the result as a requirements file. Package pages name the same version and copy a pip command.
- The answer panel compares all four targets, and pressing one switches to it. Added filters, a `/` shortcut for search, and a message with Undo after each change that replaces or removes something.
- Fixed: the answer panel was taller than a small laptop screen, so it was cut off while the page scrolled. It is now 402 pixels high instead of 590.
- Fixed: the bar with the answer changed the page's height on phones, so the page jumped. It now floats.
- Fixed: rows faded between colours as they passed under the pointer. In a browser without graphics acceleration the first draft missed 11 frames per scroll with the fade and none without it.
- The patrol picture is a 62 KB WebP instead of a 220 KB JPEG.
- No migration and no change to the workspace, matching, confirmation or permissions.

## New look and unattended repairs · 23 December 2026

- Redesigned the public site around Kestrel's web, which draws every package and target as one picture. Added a package search, a two-step Python and processor choice, and a dial that fills as packages become ready. The workspace shares the new style. Kestrel is now drawn with jointed legs, a block body and one eye, and its feet stand on the threads.
- Redrew the 3D patrol to match. Kestrel is the same blue figure in Three.js, walking a yellow web whose crossings hold the packages. A solid blue mark means a wheel, a hollow one means none and a dotted one is not checked yet. The page shares the site's menu, type and buttons, and opens on Windows x64. Movement, controls, reduced motion and the drawing for browsers without WebGL work as before.
- The public site now opens on Windows x64, the most common target. Shared links and saved lists keep their own target.
- Fixed: one refused request stopped a package for good. It now rests for a day and tries again.
- Fixed: a new package whose first check failed stopped the whole site from building.
- Fixed: a run that waited behind another one could not save its records.
- Fixed: a list saved while another tab was open could be lost, and Remove could delete the wrong list.
- Added a GitHub workflow that runs the SQLite, PostgreSQL, HTTPS, browser and scale suites on every push.
- No migration and no change to matching, confirmation or permissions.

## Public edition · 23 December 2026

- Launched a free [public site](https://faizalam70806.github.io/ryvex/) with no accounts. It checks 24 packages for four Windows targets every three hours, using the application's own matching and confirmation rules.
- Visitors can build a watch with version rules, save it in their browser, share it as a link, and see what changed since their last visit. Every package has its own page and feeds.
- Alerts reach subscribers by email through four locked GitHub issues. The Three.js patrol replays the latest recorded results.
- On narrow screens a bar keeps the answer visible while choosing packages. Script and style addresses change with their content, so an update cannot mix with cached files.
- Added `crawler/edition/`, an exporter for the [public repository](https://github.com/faizalam70806/ryvex) and 17 synthetic tests. No migration and no change to the application's behavior.

## v0.18-local · Evidence reach for operators · 23 December 2026

- Added `python -m app.pilot reach RESPONSE_ID`. It shows how many active watches and unmarked alerts share a reported result, without changing anything or naming private watches. A [correction](crawler/docs/CORRECTIONS.md) still covers only one listing.
- No migration. Repeated the Compose upgrade rehearsal with this build.

## v0.18-local · Populated upgrade rehearsal · 23 December 2026

- Added [upgrade rehearsal scripts](crawler/docs/UPGRADE.md) that seed the previous release, upgrade it, apply a correction, restore a backup and roll back. One runs on SQLite from Git history. The other runs the beta Compose stack on an empty, offline Docker host.
- Completed both from v0.17-rc1 to v0.18-local, including a reboot of the disposable guest. No product defect was found and no application code changed. See the [verification log](crawler/docs/VERIFICATION.md) for limits.
- Added seven tests. The scripts refuse a populated store, an engine with existing containers or volumes, and a host with outbound access.

## v0.18-local · Shared alert evidence and corrections · 21 December 2026

- Inbox alerts now show the original rule, file, check times and registry serials. Added private links to individual alerts, reversible read status and filtered pagination.
- Operators can [preview and apply a correction](crawler/docs/CORRECTIONS.md) for a substantiated evidence report. The operation withdraws one listing, marks the affected items and notifies eligible recipients once. Corrected alerts are excluded from pilot metrics.
- Added migration 009 with an operator-only correction history. Account erasure removes related shared records. Back up before upgrading, apply the new policies and use matching web and worker builds.
- Added a [five-step offline walkthrough](previews/replay-v0.18.md) and synthetic tests covering the 008 upgrade, scoped redaction, rollback, concurrent retries, browser interaction and delivery to a large group.
- This local checkpoint leaves real Google consent, external hosting and participant validation open.

## v0.17-rc1 · Local candidate · 21 December 2026

- Added a [development handoff](DEVELOPMENT_HANDOFF.md) so a fresh clone carries the product scope, tests, architecture and open launch decisions.
- Added `hosted.py rotate` for same-client secret replacement. It keeps existing database passwords and the identity binding key, and writes a separate candidate file.
- Added an opt-in loopback HTTPS rehearsal for authorization fields, temporary cookie handling and cancellation without a live provider. See [operator instructions](crawler/docs/HOSTED.md).
- Added `verify_release.py` and repeatable archive metadata. An isolated installation now checks the release contents, demo, migrations and tests in a single command.
- Live consent, external TLS and off-host recovery are still open. The candidate passed its own disconnected Docker secret change and reboot rehearsal with synthetic credentials.

## v0.16 · 21 December 2026

- Added private Google web-client setup, restricted IPv4 listeners, enrollment reporting and container restart checks.
- Added data analysis, web API and machine learning starter watchlists.
- Verified 161 staging tests and a two-boot Docker rehearsal using synthetic identities. See the [verification log](crawler/docs/VERIFICATION.md) for evidence and earlier releases.
