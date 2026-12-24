# Public edition

The free public site is live at [faizalam70806.github.io/ryvex](https://faizalam70806.github.io/ryvex/). Its source is the public repository [faizalam70806/ryvex](https://github.com/faizalam70806/ryvex). It has no server, database, accounts or running cost. This repository holds the source of truth.

## What it does

A GitHub Actions job is set for every three hours, but GitHub starts it late or skips it, so expect a few checks a day. The first four scheduled runs came 5 to 9 hours apart. It uses `app/sources/pypi.py` and `app/domain/evaluate.py` from the application, so matching and confirmation are the same. It records results as JSON in the public `data` folder, builds static pages and publishes them to GitHub Pages.

| Part | File |
| --- | --- |
| One bounded check of the catalog | `edition/check.py` |
| Pages, feeds, sitemap and the Three.js patrol | `edition/site.py`, `edition/templates/`, `src/` |
| Package picker, saved lists and share links | `edition/web/home.js`, `edition/web/versions.js` |
| Alerts posted to locked GitHub issues | `edition/announce.py`, `edition/alerts.json` |
| Workflow, public README and issue forms | `edition/public/` |

Visitors pick packages, set version rules and save the list in their own browser. A shared link keeps the package list after the `#`, which browsers do not send to the server. People get alerts from an Atom feed, or by email when they subscribe to one of the four alert issues on GitHub.

Private missions, following, reviewed copies, inbox decisions and corrections need accounts. They remain in the self-hosted application and are not part of this edition.

## The look

The web on the front page is drawn by `web()` in `edition/site.py` and needs no JavaScript. Yellow is the frame and the visitor's choices. A blue knot always means a wheel exists, and a hollow one means it does not. The 3D patrol uses the same marks, so no answer depends on color alone. `edition/web/card.png` is the picture other sites show for a link. Take it again at 1200 by 630 after changing the front page. `edition/web/patrol.webp` is the patrol without its controls, with its edges already faded to the page's yellow.

Keep scrolling light, because some visitors browse without graphics acceleration. Do not fade colors on elements that scroll under the pointer, do not change the page's height from a scroll handler, and keep the answer panel shorter than 600 pixels.

## Requirements files and the change list

`readRequirements()` in `edition/web/versions.js` reads a pasted file in the browser. It keeps limits the site understands, reports the rest, and nothing leaves the page. `reach()` finds the first release from which every later one has a wheel. It exists in `versions.js` and in `edition/site.py`, and a test keeps the two equal.

## Publish a change

Test here, export to a separate checkout, then push that checkout. The push starts a check and a deployment.

```sh
cd crawler
python -m pytest -q tests/test_edition.py
git clone https://github.com/faizalam70806/ryvex.git /path/to/ryvex
python -m edition.export /path/to/ryvex
```

The exporter copies only a fixed list of files and never touches `data`. Set a GitHub noreply address in the public checkout before committing. Do not edit exported files there, because the next export replaces them.

## Operate it

- **Pause:** in the public repository open Actions, choose Patrol, then Disable workflow. The site stays up and marks its results out of date after 12 hours.
- **Take it down:** open Settings, Pages, then Unpublish site.
- **A package shows "Check failed":** ordinary failures retry on the next run. After HTTP 401, 403, 404, 410 or 451 Kestrel waits a day before it asks once more. To retry sooner, set that project's `retry` to `0` in `data/state.json`.
- **Add a package:** change `app/domain/catalog.py`, run the full tests, and export. The desktop application shares this list.
- **A wrong result:** fix the rule, raise `POLICY` in `app/domain/evaluate.py` and export. The next run requests every index again.

## Limits

GitHub may start scheduled runs late or skip one. Pages show the time of the last successful check, and old results stop counting as ready. Free use depends on GitHub's current terms for public repositories and Pages. Lists saved in a browser are lost if its site data is cleared. Nothing here measures visitors, so adoption is only visible through issues, subscriptions people mention, and stars.
