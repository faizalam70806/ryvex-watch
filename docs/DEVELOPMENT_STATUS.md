# Development status · 23 December 2026

**Public edition live.** A static site with scheduled PyPI checks, feeds and GitHub alerts launched on 23 December at no cost. See the [guide](../crawler/docs/PUBLIC_EDITION.md) and [verification log](../crawler/docs/VERIFICATION.md). The application with accounts is unchanged and still local.

**Previous checkpoint.** The [populated upgrade rehearsal](../crawler/docs/UPGRADE.md) passed on SQLite and on a disconnected Compose stack, from `43a9296` to `6ee1518`. It added scripts, seven tests and documentation. A later commit, `1d0a858`, added the read-only `reach` operator command and passed the same Compose rehearsal. Current counts are 178 SQLite passes with 36 skips, 214 full staging passes and 3 scale passes. See the [verification log](../crawler/docs/VERIFICATION.md). The record below describes the 21 December application baseline.

**Stopped after v0.18-local.** Private `main` and local HEAD both resolved to `6ee1518` before this documentation change. Clean working tree, no pending implementation files. `8b9bef3` added the shared evidence, review and replay work. `6ee1518` recorded its digest and upgrade rehearsal. Previous candidate `43a9296` used schema 008. See [changelog](../CHANGELOG.md).

## Implemented and exercised locally

- Kestrel checks a bounded PyPI catalog against Windows CPython targets and package constraints. Shared metadata, cached comparisons, manual checks, scheduled refresh, retries, registry cooldowns, confirmation, withdrawals, freshness and evidence history work. File compatibility does not establish install success.
- Create, revise, pause, resume, archive, restore and inspect private missions. Starter watchlists, target comparison, Ask Kestrel, blocker isolation, historical evidence, exports and portable reports support upgrade decisions.
- Interactive Three.js patrol, node inspection, activity filters, event stream and polling fallback, reduced-motion support, status and hourly activity, desktop launch controls and operator tools. The animation is independent of polling.
- Distinct code pilot and invite-only Google beta paths, identity binding, session management, enrollment, verification, account export and deletion, rate limits, restricted PostgreSQL roles, Compose and Nginx configuration, host and secret rotation checks.
- Reviewed independent public copies, discovery, follows, mute, unfollow, forks, withdrawal, public aliases, feedback, moderation, eligibility-gated rankings and private decision metrics.
- Grouped inbox with revision-specific before/after evidence, filters, cursor paging, individual links, read/unread and reversible decisions. Reviewed correction previews, transactional application, restricted history, redaction and scoped follow-up. [Exact behavior](../crawler/docs/CORRECTIONS.md).
- SQLite backups, encrypted PostgreSQL recovery, privacy reconciliation, portable release verification and simulated replays. See [verification history](../crawler/docs/VERIFICATION.md) for narrower version-specific coverage.

## Last verified results · 21 December, prior to this docs-only transfer

| Exercise | Observed |
| --- | --- |
| Clean ZIP | 170 files, 72 relative links, 7 original worker tests passed |
| SQLite suite | 170 passed, 36 opt-in skips |
| Full local staging | 206 passed with PostgreSQL, HTTPS proxy, Chromium, simulated provider and encrypted recovery |
| Separate scale suite | 3 passed. 1,000 followers, 990 original alerts marked, 988 eligible correction notices after a further mute and departure |
| Cross-version SQLite | Actual 008 ZIP data backed up, upgraded to 009, corrected and restored. Private evidence, decision and read time survived, old credentials removed |
| Offline HTML | All five steps tested at 320, 375 and 1280 px with JS and networking disabled |
| Fresh private clone | ZIP and replay reproduced byte for byte. [Digest and details](../DEVELOPMENT_HANDOFF.md) |

The original browser test assumed one panel per alert. It was fixed to cover two grouped creator results and one follower result. The narrow header and duplicate accessible step names were also fixed. No unresolved reproducible defect was recorded at handoff. Coverage does not exclude unknown bugs.

## Boundaries, debt and local state

- The in-place Compose upgrade is proven only with synthetic data on Linux amd64, without a TLS edge or live polling. The Google secret rotation evidence still belongs to v0.17-rc1.
- Google exchange, registry changes and users in these rehearsals were synthetic. Real consent, public ingress, off-host recovery, invitation-only adoption and payment demand remain unverified. Notifications are in-app. No general-purpose crawler builder, second production source or paid tier.
- Serialized writers bound throughput. A correction covers one listed change and cannot recall downloads or fix other copies. Ordinary withdrawal removes the recipient list. A corrected grouped alert is excluded from metrics as a whole. Retention, broader audit requirements and incident handling need review before expanding.
- The last desktop check left the real SQLite workspace on 008 and the service inactive. Recheck locally before any operator work. No desktop data, keys, machine settings, private notes, participant records, backups, temporary test tools or generated release ZIPs are required in Git. Rebuild from source. Earlier ignored machine files are not a second code branch.
