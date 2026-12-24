# Ryvex

**[Is your Python upgrade ready on Windows?](https://faizalam70806.github.io/ryvex/)**

Ryvex checks whether popular Python packages have a wheel for Python 3.15 and 3.14 on Windows x64 and ARM64. A wheel is a file pip can install without a compiler. Pick your packages, see what is missing, and get told when it changes. It is free and needs no account.

[![The front page: a spider's web where each thread is a package and each solid knot is a wheel](https://faizalam70806.github.io/ryvex/assets/card.png)](https://faizalam70806.github.io/ryvex/)

This repository runs the live site and keeps its recorded checks. The full project, with the self-hosted workspace, tests and design notes, is [ryvex-watch](https://github.com/faizalam70806/ryvex-watch).

## Get alerts

- **Email:** open an alert page under [issues labelled `alerts`](https://github.com/faizalam70806/ryvex/issues?q=label%3Aalerts) and choose **Subscribe**. GitHub sends the email.
- **Feed:** every package and target has an Atom feed. The links are on the website.

An alert is posted after two separate checks agree.

## How it works

A scheduled GitHub Actions job asks [PyPI's index API](https://docs.pypi.org/api/index-api/) about a fixed list of packages a few times a day, using conditional requests. It compares file tags and declared Python limits with each target, records the result in [`data`](https://github.com/faizalam70806/ryvex/tree/main/data), and publishes a static site. It does not download or run packages.

A wheel is evidence, not a guarantee. Ryvex does not test packages, their dependencies or your code.

## Help

[Report a wrong result or ask for a package](https://github.com/faizalam70806/ryvex/issues/new/choose). Reports are public, so leave out private project details.

## Run it yourself

```sh
python3.12 -m venv .venv
. .venv/bin/activate
python -m pip install --require-hashes -r edition/requirements.txt
python -m edition.check data
python -m edition.site data _site
python -m http.server --directory _site
```

The code is under the [MIT License](https://github.com/faizalam70806/ryvex/blob/main/LICENSE). Three.js and the fonts keep their own licenses, listed in [`vendor/NOTICE.txt`](https://github.com/faizalam70806/ryvex/blob/main/vendor/NOTICE.txt). Ryvex is independent of PyPI, Python and Microsoft.
