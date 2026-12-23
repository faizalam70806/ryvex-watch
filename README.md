# Ryvex Watch

[![Checks](https://github.com/faizalam70806/ryvex-watch/actions/workflows/checks.yml/badge.svg)](https://github.com/faizalam70806/ryvex-watch/actions/workflows/checks.yml)

**A new Python version is out. Will your packages install on Windows yet?** Ryvex answers that before you upgrade. Its crawler, Kestrel, watches PyPI for ready-made files (wheels) that match your Python version and processor, and tells you when one appears or is withdrawn.

**[Open the live site](https://faizalam70806.github.io/ryvex/)**, free and without an account.

<p align="center"><a href="https://faizalam70806.github.io/ryvex/"><img src="previews/site-home.png" width="700" alt="The Ryvex front page. Five chosen packages are highlighted on a spider's web that shows every result"></a></p>

**Result on 23 December 2026:** 23 of 24 packages had a wheel for Python 3.15 on Windows x64, and 18 of 24 on ARM64 ([current records](https://github.com/faizalam70806/ryvex/tree/main/data)). A wheel is evidence, not a guarantee.

The site needs no setup. To run the self-hosted workspace on your computer, with Python 3.12:

```sh
sh crawler/start.sh
```

Each thread is a package and each ring is a Python version and processor. A solid knot means a wheel exists. A hollow one means pip would have to build the package from source, which often fails on Windows.

| Pick your packages and get one answer | The self-hosted workspace |
| --- | --- |
| ![A list of packages beside a panel that reads 3 of 5 have wheels](previews/site-board.png) | ![A mission page that reads 3 of 5 matched, with the packages that block the upgrade](previews/workspace-mission.png) |

[![Kestrel, a blue spider with one yellow eye, on a web of five packages beside a card about pandas](previews/patrol.png)](https://faizalam70806.github.io/ryvex/patrol/)

Kestrel walks the same web in 3D. The workspace and patrol pictures use synthetic data.

## What is in this repository

| Part | What it does |
| --- | --- |
| **Public site** | A scheduled job checks 24 packages for four Windows targets, records the evidence as JSON, and publishes static pages, feeds and email alerts through GitHub. It has no server or database. |
| **Workspace** | A FastAPI application for private package lists, version rules, an evidence history, an inbox, shared reviewed copies and corrections. It runs on SQLite for one person or PostgreSQL for several. |
| **Kestrel patrol** | A Three.js spider that walks the package network and replays recorded checks. [Watch it](https://faizalam70806.github.io/ryvex/patrol/). |

```mermaid
flowchart LR
  PyPI["PyPI index"] -->|conditional requests| Fetch["Bounded fetch"]
  Fetch --> Match["Wheel tags and Python limits"]
  Match --> Settle["Second check must agree"]
  Settle --> Site["Public site, feeds and alerts"]
  Settle --> Store[("SQLite or PostgreSQL")]
  Store --> Space["Workspace and inbox"]
```

## Engineering worth a look

- **No false alarms.** Projects upload files in stages, so one look proves little. A new wheel needs two checks at least 30 minutes apart, and a missing one needs a day. Timeouts and old results never count as ready. See [`evaluate.py`](crawler/app/domain/evaluate.py).
- **One request serves everyone.** People watching the same package share a single check, with leases, back-off and `Retry-After` support. See [`worker.py`](crawler/app/jobs/worker.py).
- **Separation enforced by the database.** On PostgreSQL the web, worker and operator use different logins, and row policies keep each member's data apart. See [role setup](crawler/docs/POSTGRES.md).
- **Tested against the real thing.** Every push runs the suite on SQLite, then again on PostgreSQL 16 with a private HTTPS proxy and a real browser. See the [workflow](.github/workflows/checks.yml) and [verification log](crawler/docs/VERIFICATION.md).

## Run the workspace

Use Python 3.12. On Linux or macOS:

```sh
cd crawler
sh start.sh
```

On Windows run `crawler\start.cmd`. Then open [the crawler](http://127.0.0.1:8180/) or [create a four-package mission](http://127.0.0.1:8180/missions/new?project=numpy,pandas,duckdb,pyarrow). Keep the process running for scheduled checks. This starts real requests to PyPI.

To see the workflow without running anything, download the [interactive replay](previews/Ryvex-Community-Replay.html) or [Recovery Lab](previews/Ryvex-Recovery-Lab.html) and open the file in a browser. Both use simulated data.

## Run the tests

```sh
cd crawler
python3.12 -m venv .venv
. .venv/bin/activate
python -m pip install -r requirements-dev.txt
python -m pytest -q
```

The PostgreSQL, proxy and browser checks need extra programs, listed in the [staging guide](crawler/docs/STAGING.md).

## Status and limits

The public site is live. The multi-user workspace is a local beta: it has been rehearsed with synthetic members but has never been hosted for real ones. A wheel is evidence, not a guarantee. Ryvex does not install packages or test your code.

## Guides

- [Architecture](docs/ARCHITECTURE.md), [decisions](docs/DECISIONS.md) and [changelog](CHANGELOG.md)
- [Workspace usage](crawler/README.md) and [public site](crawler/docs/PUBLIC_EDITION.md)
- [Invitation-only setup](crawler/docs/HOSTED.md), [operations](crawler/docs/OPERATIONS.md) and [recovery](crawler/docs/RECOVERY.md)
- [Resume development](DEVELOPMENT_HANDOFF.md) and [product research](PLANS.md)

The two ZIP files at the top level are inputs for the [delivery benchmarks](benchmarks/v0.13/README.md).

The code is under the [MIT License](LICENSE). It does not cover Three.js, the fonts and Google's sign-in button picture, which keep their own [terms](crawler/vendor/NOTICE.txt). Ryvex is independent of PyPI, Python and Microsoft.
