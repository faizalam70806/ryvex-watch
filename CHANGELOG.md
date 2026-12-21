# Ryvex Watch changelog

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
