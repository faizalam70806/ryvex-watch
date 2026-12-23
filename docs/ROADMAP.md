# Roadmap and gates

The owner's original phases were product research and selection, product specification, costed architecture, interactive design and delivery planning. [PLANS.md](../PLANS.md) retains the research, backlog, daily breakdown, 100/1,000/10,000-user assumptions, growth and pricing experiments. Recheck provider pricing before spending. Calendar estimates are planning history, not elapsed days or proof of user validation.

| Original window | Deliverable and current gate |
| --- | --- |
| Days 1–7 | Interview target users, compare alternatives, sample wheel metadata, retain evidence, share checks and demonstrate a working patrol. Local prototype exists. Interview evidence remains unconfirmed. |
| 8–14 | Ownership, migrations, sign-in and isolation. Locally rehearsed. Real provider return still needed. |
| 15–21 | Leases, deduplication, confirmation and failure recovery. Local tests cover inbox delivery. Outbound email remains optional. |
| 22–28 | Reviewed publication, discovery, following, forks, history and inbox. Implemented locally. No live cohort. |
| 29–35 | Moderation, privacy, operations and recovery. The populated upgrade was rehearsed on 23 December. Hosting needs permission. |
| 36–42 | Mobile, concurrency, evidence checks and interviews. Synthetic testing exists. Retention and payment evidence remain open. |
| 43–45 | Decide on a capped public launch only if access, evidence, recovery and participation gates pass. Otherwise stay invitation-only. |

## Priority after v0.18-local

The owner chose a zero-cost launch on 23 December 2026. The [public edition](../crawler/docs/PUBLIC_EDITION.md) replaces hosting as the first real test of demand. Items 2 and 3 wait for a budget or a donated host.

1. **P0 local, done 23 December** — [upgrade and recovery exercise](../crawler/docs/UPGRADE.md). Migrated and restored accounts, permissions, evidence, redaction and delivery were checked. Repeat for each candidate.
2. **P0 before live use** — only with approval, secure an isolated host and web client. Test DNS, TLS renewal, ingress restrictions, real consent and return, revocation, deletion, off-host restore and operator response to incorrect evidence. No participant data before operational checks.
3. **P1 invited validation** — with outreach approval recruit a small independent group. Observe creation → approval → follow → confirmed alert → decision. Use [measurement rules](../crawler/docs/VALIDATION.md). The working hypothesis is four of the first ten eligible recipients acting within seven days after all ten have a full observation window. This is a founder threshold, not market proof. Low exposure is inconclusive. Investigate false all-clears before expansion.
4. **P2 conditional** — compare repeat use with current workflows. Test demand for coordination, private team features and reports before billing. Keep useful public evidence accessible. No approved price, payment system, next version number or final-release date.
5. **Later options** — richer identities, public activity, additional permitted feeds and specialized crawler categories from [context](PROJECT_CONTEXT.md). Validate each independently. Scale by distinct projects and cadence, measure lease delays, writer contention, storage, fan-out and backup time before adding queues or services. Stay within the solo developer budget. Avoid per-follower source traffic and unnecessary AI API cost.
