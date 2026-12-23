# Next tasks

The account-free [public edition](../crawler/docs/PUBLIC_EDITION.md) launched on 23 December 2026 at no cost. The owner has no hosting budget, so improve that edition first.

## Public edition

1. After a few days, confirm that scheduled runs arrive and that the first real change produced one alert per target.
2. Watch for package requests and wrong-result reports. Answer with evidence. Public replies need the owner's approval.
3. Add packages only when someone asks for them. Keep the catalog bounded.

## Earlier milestone

The populated v0.17-rc1 to v0.18-local upgrade, correction, restore and rollback passed on 23 December 2026. The [upgrade guide](../crawler/docs/UPGRADE.md) repeats it and the [verification log](../crawler/docs/VERIFICATION.md) records what ran and what it does not prove.

## Needs the owner

These apply only to the version with accounts, which needs a paid or donated host. These need an explicit decision. Do not start them from a general request to continue.

1. **Private host.** Choose a dedicated host, hostname and backup destination, with a spending limit. Then follow the [host checklist](../crawler/docs/HOSTED.md) for DNS, TLS renewal, tester restrictions and an off-host recovery drill.
2. **Google web client.** The owner registers it and enters its secret privately. Then test real consent, cancellation, a returning session, revocation and deletion.
3. **First participants.** Approve outreach and wording. Then observe creation, approval, follow, alert and decision using the [measurement rules](../crawler/docs/VALIDATION.md).
4. **Retention period and operator contact.** Both must be set before a real person's data is stored.

## Local work without approval

- Before any new candidate run `python verify_release.py`, the [staging suite](../crawler/docs/STAGING.md) and `python upgrade_lab.py --new HEAD` from `crawler/`. A new migration also needs the Compose rehearsal, with its expected schema numbers updated.
- The desktop workspace was last recorded on schema 008 with its service stopped. Upgrading it is the owner's choice. Back it up first using [operations](../crawler/docs/OPERATIONS.md).
