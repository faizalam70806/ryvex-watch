# Reviewing a disputed shared alert

A report is a request for a human review. Kestrel checks file metadata and compatibility tags. An installation failure alone does not establish that the record was wrong.

## See the workflow offline

With dependencies installed in the virtual environment, run this from the crawler directory. Choose a new output path.

```sh
python -m app.community_replay example.html
```

Open the file in a browser. Choose a step with the pointer or use Tab and the arrow keys. The same exercise is available from **Inbox → See a simulated alert → Explore a simulated shared watch**. The download works offline with JavaScript disabled.

The replay creates a separate temporary SQLite store even when a real database URL is configured. It creates two synthetic workspaces, approves an independent watch, follows it, runs scheduled jobs with simulated replies, records a decision and flags the evidence. The operator's finding is scripted. Counts come from those records. No real package verdict, account, email, login or pilot result is involved. The file contains the snapshots after this run, so changing steps never submits a command.

## Check your inbox

Expand **Evidence** to compare the earlier result with the result that triggered the alert. Each item has its own rule, target, file, serial and check time. The date on the alert is its delivery time. A final unblock can wait for a sibling package to be checked again. A PyPI link opens the current files and can differ from the saved evidence.

For a listed result, follow the shared title to its page. A currently verified follower can choose **Evidence looks wrong** on a recent confirmed discovery. This flags the result. Your answer to **Did this alert change your plans?** is separate and private.

An operator-confirmed correction marks the affected item on the original alert. The **Corrections** view includes marked originals and new correction notices. A new notice links back to the recipient's original. A withdrawn shared copy hides its title, link, file and version. Other evidence on a grouped alert remains accessible. Read status and decisions are independent.

## Operator workflow

Use the trusted owner terminal for the intended pilot database. In the isolated beta use the same commands prefixed by `beta_compose run --rm --no-deps migrate` from the [host guide](HOSTED.md). Keep response and listing references private.

1. Run `python -m app.pilot responses`. Locate an open `wrong` report. Check the package, target, serial and file against the original reviewed change. Reconcile later PyPI uploads or withdrawals before deciding. A correction is possible only while the copy is listed. A normal withdrawal removes the follow list.
   To see how far the reported result spread, run `python -m app.pilot reach RESPONSE_ID` before and after a correction. It changes nothing. It counts active private watches and lists active shared copies that currently hold the same status, version and file for that package and target. It also counts delivered alerts that carry the result and are not marked. Private watch names, owners and handles are never printed. Another target or a different file is outside the count, so check those separately if the selected version itself is wrong.
2. If the report is mistaken, use `python -m app.pilot dismiss RESPONSE_ID`. An ineligible vote can be removed using `invalidate RESPONSE_ID`. Neither command sends a notice.
3. For a substantiated error, choose **version** for a bad release selection, **file** for incorrect file availability or **target** for an incorrect compatibility result. Replace both identifiers below. Review the preview, especially the number of subscriptions that will end.

```sh
python -m app.pilot correct RESPONSE_ID --listing LISTING_ID --reason target
```

4. Only after review, repeat with `--apply`. This withdraws the **entire** listing and archives its monitor. It cannot be undone by the CLI. Concurrent changes between preview and apply can alter counts. Applying rechecks the open report, listing and audience in the writer transaction.

```sh
python -m app.pilot correct RESPONSE_ID --listing LISTING_ID --reason target --apply
python -m app.pilot corrections
```

5. Check the recorded counts. If the evaluator may be faulty, suspend checks, investigate other missions with the same inputs using `reach`, and use separately approved channels for any necessary outreach. A reviewed correction only covers that public change. It does not repair the evaluator, revise PyPI facts, recall downloads or alert other independent copies. Resolve the cause before accepting another submission.

## Who gets an update?

| Recipient at application time | Original shared item | New inbox notice |
| --- | --- | --- |
| Unmuted follower who received the exact change | Marked | One |
| Muted or former follower who received it | Marked | None |
| Later follower with no matching delivery | None | None |
| Creator, private fork or another listing only | Unchanged | None |

All follows of this listing end. No email or webhook is sent. Original decisions remain clearable. Marked originals and new correction notices are excluded from the [pilot measurement](VALIDATION.md). Because one answer applies to an entire alert, this exclusion also covers grouped alerts after the affected item is erased. A copy can have confirmed changes that never generated an alert, so zero deliveries is a valid preview.

The operator history stores the copy, confirmed change, reason, timestamp and aggregate counts. The report's moderation outcome remains in the reporter's personal records. Removing a reporter does not erase a correction issued to other recipients. Purging the curator removes the listing, its correction record and corresponding public inbox items. Independent private evidence survives. The history is an operational record subject to deletion.
