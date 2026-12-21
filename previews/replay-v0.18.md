# A shared watch, from first check to correction

Download [the self-contained replay](Ryvex-Community-Replay.html) and open it in a browser. Choose one of the five steps or press Tab and use the arrow keys. The synthetic exercise can run offline with JavaScript disabled. A GitHub file preview shows source, so use the raw file download there.

[Desktop](replay-v0.18-1280.png) · [375 px](replay-v0.18-375.png) · [320 px](replay-v0.18-320.png)

The [generator](../crawler/app/community_replay.py) uses an isolated SQLite store. It runs the actual worker, listing, feedback and correction paths. Registry responses, membership, elapsed time and review decisions are scripted. The saved HTML includes its fonts, licenses and Kestrel artwork. It contains no active sessions. See [operator instructions](../crawler/docs/CORRECTIONS.md) for the real review process.

## Reproduce from a checkout

From `crawler/`, activate the development virtual environment and choose a new filename. Under Linux, these commands generate a fresh file and compare it with the checked-in preview. The browser test uses the opt-in staging dependencies.

```sh
python -m app.community_replay /tmp/ryvex-replay-check.html
cmp /tmp/ryvex-replay-check.html ../previews/Ryvex-Community-Replay.html
RYVEX_TEST_BROWSER="$CHROMIUM" python -m pytest -q tests/test_browser.py::test_downloaded_community_replay_is_offline
```

## Visual review

The existing Ryvex concept pairs a dark technical interface with a mint crawler, clear task headings, evidence rows and a visible simulation label. The approved product assets are reused from the application. All three screenshots above show the third step.

| Area | Design reference | Initial render or risk | Final treatment |
| --- | --- | --- | --- |
| Header | One-line brand and separate demo indicator | Both labels broke onto two lines at 320 px | Smaller mark and compact spacing below 370 px keep both on one line |
| Crawler | The crawler identifies the network | A full network scene would crowd the decision on a phone | The existing Kestrel illustration sits beside the heading at both widths |
| Evidence | The package and target remain legible | The long wheel name competes with the narrative | The desktop evidence column becomes a full-width block on phones. Long strings wrap |
| Status | Mint for success and amber for caution | A color-only distinction would hide the current verdict | Text names the state in every step and the selected label has an underline |
| Step selection | Each control has a unique name | The accessibility tree included the secondary Next label in a radio name | Each radio points to its single visible label. Arrow keys change the visible result |
| Role details | Ruled rows remain scannable on phones | A three-column layout squeezes the explanation | The count stays beside the role and the explanation moves underneath below 780 px |

The initial browser check covered the application route. The file test exercised all steps offline and checked width, keyboard selection, heading fit, errors and requests. These checks do not measure adoption.
