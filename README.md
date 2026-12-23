# Ryvex Watch

**v0.18-local** · Local beta candidate · Python package monitoring for Windows upgrades

Kestrel checks public PyPI file metadata for the packages you need together. Choose a CPython version and a Windows architecture, inspect the evidence for each package, and follow confirmed changes in your inbox. A matching wheel is a reason to try a build. The application never downloads or installs the packages it monitors.

![Kestrel in the offline exercise with a simulated rate limit](previews/lab-wait-1280.png)

## Use the free public site

[Is your Python upgrade ready on Windows?](https://faizalam70806.github.io/ryvex/) needs no account or installation. See [how it is published](crawler/docs/PUBLIC_EDITION.md).

## Explore the community workflow offline

[Download the interactive replay](previews/Ryvex-Community-Replay.html) and open the saved file in a browser. It shows how a single package check serves a creator and a follower, how an alert is confirmed, and what happens after a human review. Every account and registry response in this walkthrough is synthetic. See the [phone and desktop previews](previews/replay-v0.18.md).

In the application, open an inbox alert to compare the exact before and after evidence. Use **Unread**, **No decision** or **Corrections** to find the alerts you need. A verified follower can flag a discovery for [operator review](crawler/docs/CORRECTIONS.md).

## Start locally

Use Python 3.12. From the repository root run the following on Linux or macOS.

```sh
cd crawler
sh start.sh
```

On Windows run `crawler\start.cmd`. The launcher sets up a virtual environment. Open [the crawler](http://127.0.0.1:8180/) or [create a four-package mission](http://127.0.0.1:8180/missions/new?project=numpy,pandas,duckdb,pyarrow). Keep the process running for scheduled checks.

## Prepare an invitation-only beta

Start with the [local rehearsal and Google setup guide](crawler/docs/HOSTED.md). You can run the staging checks without a domain or Google credentials. The beta keeps member workspaces separate and lets new members review a data analysis, web API or machine learning watchlist before saving. See the [desktop and phone previews](previews/starter-v0.16.md) with demo data.

## Monitor a running worker

Open [Crawler status](http://127.0.0.1:8180/status) for the worker heartbeat, last attempts and queue. Select an hour to inspect successful metadata responses, unchanged results and failures. Package details stay local. Linux desktop users can opt into [starting the operator service at login](crawler/docs/OPERATIONS.md#desktop-login).

## Try the offline exercise

Download [Recovery Lab](previews/Ryvex-Recovery-Lab.html) and open the HTML file in your browser. It uses dated sample files and simulated worker responses. After the simulated rate limit, choose **Skip 60 s**, then **Retry 1** and **Inspect gap**.

## Project guides

- [Resume development](DEVELOPMENT_HANDOFF.md) and [changelog](CHANGELOG.md)

- [Usage, architecture and testing](crawler/README.md)
- [Ask Kestrel and inspect evidence](crawler/docs/QUESTIONS.md)
- [Google sign-in and restricted host setup](crawler/docs/HOSTED.md)
- [Private beta setup](crawler/docs/BETA.md) and [staging checks](crawler/docs/STAGING.md)
- [Backup and recovery](crawler/docs/RECOVERY.md)
- [Verification log](crawler/docs/VERIFICATION.md) and [local delivery benchmarks](benchmarks/v0.13/README.md)
- [Product research and roadmap](PLANS.md)

The default service is for a trusted local operator. Multi-user staging requires separate configuration. The two source archives at the repository root are reproducible benchmark inputs. The current editable source is in [crawler](crawler/).
