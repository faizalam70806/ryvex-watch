# Ryvex Watch v0.13 · shared and independent watches

These local experiments measure how long the worker takes to apply one source response to many workspaces. All workspaces and replies are synthetic. The runs used the application code from the [verified source ZIP](../../Ryvex-Watch-v0.13.zip) on Linux and PostgreSQL 16.2 with a private Unix socket. No public listener, live PyPI requests, Google accounts or outbound notifications were involved.

## Results on 21 December 2026

Each entry is the median in milliseconds from three runs of the same workload. The comparison used the two files in candidate over the extracted v0.13 release. The candidate became v0.14 with formatting and import-order cleanup. Some tests ran concurrently on the same laptop. Treat changes of a few milliseconds as inconclusive.

| Workload | Size | v0.13 | Batched |
| --- | ---: | ---: | ---: |
| Private watches | 10 | 44.57 | 23.65 |
| Private watches | 100 | 308.38 | 91.48 |
| Private watches | 1,000 | 2,975.97 | 1,054.67 |
| Shared followers | 100 | 27.85 | 37.81 |
| Shared followers | 1,000 | 177.66 | 169.10 |
| Shared followers | 10,000 | 1,124.71 | 1,132.28 |

For 1,000 private watches the confirming transaction went from 9,012 SQLAlchemy executions to 44. The 10,000-follower shared watch already used grouped inserts. Its median remained near 1.1 seconds. At 100 followers the candidate was slower. Keep the pilot small and monitor write delays because these transactions still hold the central writer lock. There is no evidence here about concurrent interactive capacity or 10,000 distinct private watches.

View the [batched independent trials](batched-independent.csv) and [batched shared trials](batched-followers.csv). Repeat either command below with `--candidate` and a new output filename to test the candidate. This overlays two application modules in the temporary extraction.

## How to interpret the numbers

The timer for confirmation starts after the worker acquires a claim. It includes the call to finish, all rule and alert processing inside it, SQL instrumentation and the transaction commit. It excludes seeding, source latency, the competing claim attempts, verification and client rendering. The SQL counters report calls observed by SQLAlchemy. An insert can contain many rows. Timings are descriptive measurements on one development computer. Three trials cannot establish a service objective or predict production throughput.

- Each shared run creates a curator's original private mission, a reviewed public copy and a set of followers. One in a hundred follows is muted. The private notice goes to the curator. Other recipients must see only the public copy. [Shared raw results](followers.csv)
- Each independent run creates a private mission per workspace for the same target, rule and package. The expected result is one private notice per owner with the correct name and identifier. [Independent raw results](independent.csv)
- Each run uses three observations. First a source archive has no matching wheel. Next a wheel appears. A delayed revalidation confirms the match. Before confirmation the inbox must remain empty. Eight concurrent claim attempts compete for the confirming observation. Only one succeeds. Applying that completion a second time must fail. The check compares actual recipient identities with the expected set and rejects duplicates.

## Repeat with the same release

Activate the crawler's development environment and put PostgreSQL 16 utilities on PATH. Run as a non-root user from this directory with fresh output filenames. Each command creates three separate trial databases per size. The launcher provisions the real worker role in an isolated cluster under /tmp and shuts it down at the end. Only the temporary copy of the scale test changes.

```sh
python measure.py new-followers.csv
python measure.py new-independent.csv --private
```

## Final v0.14 archive check

The packaged release passed 18 more trials on the same local machine. These runs used the checksum-verified v0.14 ZIP directly with only the temporary scale test replaced. The 1,000 private watches required 44 SQL calls per confirming transaction. All expected recipients matched at every size. The timing variation between the candidate and final runs reinforces the need for tests on the intended host.

| Workload | Small | Medium | Large |
| --- | ---: | ---: | ---: |
| [Private watches](release-independent.csv) | 10 · 24.93 ms | 100 · 82.77 ms | 1,000 · 890.06 ms |
| [Shared followers](release-followers.csv) | 100 · 27.04 ms | 1,000 · 161.89 ms | 10,000 · 1,069.69 ms |

The times are medians of three trials. Repeat the commands above with the additional `--release` option and new CSV filenames. Leave off `--candidate`.
