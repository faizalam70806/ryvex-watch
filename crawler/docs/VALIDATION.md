# Does an alert change an upgrade decision?

Use a dedicated beta database and the [staging guide](BETA.md). A working crawler is only one part of this experiment. A registry match says which Python distributions are available. The build still needs to run.

## Before inviting anyone

- Start with a real release lead, instructor or maintainer who can describe a delayed upgrade. Ask for the exact Windows architecture, CPython target and packages they would check together. Confirm the catalog and supported constraints fit the case. Do not collect a private repository or dependency file.
- Agree on what counts as a useful change. Examples include retrying a blocked build when a missing wheel arrives or deferring a rollout after a confirmed regression. A user can follow a reviewed copy or create a private mission. The first successful check establishes a baseline without a notification.
- Exclude staff, test accounts and duplicate participants from verification. Explain how the optional answers are used before verifying a person. Verification also enables feedback on public discoveries. If a real person opts out, use the unverify command. Never seed the beta with synthetic responses.

## Collect a decision

Open a confirmed notice in the inbox and check its evidence. The expandable question offers four answers. The first three indicate action. **Took no action** is an explicit response. **Clear answer** removes the current response. Reading and answering are independent. A choice records a self-report only. Ryvex never runs a build or sends a message based on a click. All changes grouped into a single notice share one answer.

The UI shows the newest 100 notices and a link to older results. The HTML inbox and `GET /v1/me/inbox` accept an optional exclusive integer `before` cursor and a `view` of `all`, `unread`, `unanswered` or `corrections`. Filtering happens before the page limit. Use `?alert=ID` alone to retrieve a single owned alert. Missing and foreign records both return 404. The API returns a list even for a single alert. Each available evidence snapshot is tied to the original mission, revision, target, package and confirmed change. Missing or withdrawn evidence is never filled in with the latest scan.

Use same-origin POST on `/inbox/{id}/read` or `/inbox/{id}/unread` to change read status. POST /inbox/{id}/decision accepts a same-origin choice of retry, defer, share, none or clear. The member can only respond to their own notices. The latest choice and time appear in the private export. Repeating an identical answer preserves the original time.

## Review the cohort

In the owner environment run `python -m app.pilot impact`. In the isolated Compose beta run `beta_compose run --rm --no-deps migrate python -m app.pilot impact`. The output contains counts only. Local operator workspaces, code-only pilot members, disabled identities, unclaimed invites and unverified accounts are excluded.

- **Last 28 days** counts distinct eligible workspaces that received a notice, reported any decision or reported an action. Receipt uses the notice timestamp. Reports use the most recent decision timestamp for each retained notice. Someone can act on an older alert, so these counts are independent. Do not treat their ratio as a conversion rate.
- **First ten** uses the earliest notice per currently eligible workspace. Each workspace can count once. A retry, deferral or handoff reported within seven days of the first alert counts for the experiment. Until ten workspaces have each completed a full week, the report says insufficient exposure. Four actions out of ten is a founder pilot threshold, without statistical or market significance.
- [Corrected alerts](CORRECTIONS.md) and follow-up correction notices are excluded from all counts. If the earliest alert is corrected, the next eligible notice becomes the first. A previous answer remains clearable. New answers on these alerts are rejected.
- Eligibility and answers can change. Account deletion, verification changes and cleared or revised responses affect the next calculation. The report is a current snapshot. It is unsuitable for immutable cohort accounting. No public leaderboard is derived from these answers.

## Decide what to build next

For each early alert compare the linked file, version and target against PyPI. If there is a false all-clear, suspend checks, preserve evidence, review any shared report before withdrawal and contact affected testers through an approved channel and investigate before adding another audience. When exposure is low, ask a participant to show the last upgrade decision they actually made. A quiet inbox is inconclusive. If people act but rarely return, test the portable comparison report before building a paid subscription.
