# Ask Kestrel · v0.10

Open an active mission and choose a question below wheel coverage. Answers use stored Ryvex records. Reading an answer neither queues checks nor creates a mission. No AI account or external question service is involved.

## What’s blocking me?

This answer uses the mission's current revision and distinguishes a missing file from unavailable, withdrawn, stale, failed and provisional results. Check the date and the linked PyPI file list. An unresolved project cannot contribute to an all-clear. A first successful observation establishes a baseline. A matching wheel is evidence of file availability only. Build and dependency validation remain separate.

**Start patrol here** opens the interactive network at that project. The patrol can initiate checks through the shared worker. The selected project is visited first and the patrol continues through the mission. Reduced-motion visitors can resume the paused patrol. **Ask Kestrel** on a mission node returns to the saved blocker view. The network displays observations as they arrive. A pending change still needs confirmation on the mission page.

For a current gap, **Watch this blocker** offers a separate private draft. Exact version rules use the builder's supported numeric format. Latest stable removes version limits. If the original constraint differs, Keep preserves it. Check the target, name and schedule in the builder, then choose Create mission. Opening the builder has no side effects. Revised, refreshed or otherwise outdated links may require reopening the blocker. The separate mission starts with its own baseline. Existing list alerts continue to depend on the entire list.

## What changed?

Shows up to five recent confirmed transitions for this revision with before and after evidence. It excludes baselines, pending observations and cancellations. The count of pending projects is shown separately. Earlier revisions remain available in Change history.

## Which target fits?

Uses the latest available shared metadata, applying the same project rules across the supported Windows targets. Gains include the matching file and serial. Losses and unresolved rows are shown separately. This comparison is a preview and may differ from confirmed status. For a per-package breakdown, open Compare targets. Copying a target starts a new draft.

## API

Use an authorized session and the same private mission ID as the profile. A GET without the question returns the existing mission representation. The query options below return only the answer projection. Use the equivalent HTML path without /v1 and add #ask to focus the question area.

```text
GET /v1/missions/{id}?ask=blockers
GET /v1/missions/{id}?ask=changes
GET /v1/missions/{id}?ask=targets
```

The response contains question, revision, target, total, paused, headline and rows. Unknown questions return 422, historical revisions return 409 and unavailable workspaces return 404 for signed-in callers. Comparison answers use the same request budget as Compare targets. A paused mission keeps its last observations and does not offer patrol links.

## Mission terminal · v0.11

A saved patrol has a selector in the terminal header. All activity includes browser movement and committed worker events. Patrol only shows this tab's visible checks. Worker only shows events for the current saved revision since the tab was opened. Timestamps use UTC. A linked stream can be quiet between checks. The crawler can finish moving while new worker rows continue to arrive.

The initial cursor comes from the latest stored event on that mission. While hidden the tab closes its connection. On return the browser requests later events in ID order. Reconnects ignore previously displayed IDs. Restarting the patrol or clearing the terminal removes local display history, leaving the cursor and database intact. Copy activity copies only the selected view. The terminal holds at most 240 entries across views. Worker events do not increment the animated patrol totals.

The network returns to the mission page when a pause is received. Loss of access or a new revision during the stream resets the view. A closed stream can be retried by reloading the page. A cached patrol answer can precede the worker's confirmation. Check the mission detail for confirmed status, full evidence and change history. The offline demo and the unsaved network have no mission subscription.

On a phone, a link to a specific blocker directs the patrol without covering the crawler. Tap the node after it is checked to open the evidence card. On desktop that link opens the card immediately. In reduced-motion mode press Resume to begin.
