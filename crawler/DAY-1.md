# Ryvex Watch · Day 1

**Goal** — Kestrel performs one real, inspectable crawl of the existing twelve-node network from a local browser. Keep the standalone demo usable offline.

**Scope** — Reuse the spider and its controls. Contact only public package metadata on PyPI, at most once a second. Show actual observation times, the version and supporting file, cached results and failures in the terminal. Store the latest successful metadata locally. No credentials, accounts, arbitrary URLs or package execution.

**Done when** — An uninterrupted live patrol reaches all twelve projects. A confirmed file and a missing wheel give different outcomes. A failed fetch never creates a gap. Restarting reuses recent observations. The offline HTML still works without the local worker.

**Try it** — Redirect Kestrel to any unchecked node, inspect the evidence after it finishes and try the same network on another target. Note whether the result explains why that node changed color.

**Boundary** — This first patrol is driven by the open browser. Scheduling while the tab is closed and serving multiple users are later work.
