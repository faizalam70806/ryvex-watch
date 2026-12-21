# Ryvex Watch · Ask a crawler

**Design addendum · 20 December 2026 · Proposed experience only**

The most useful interaction is turning a one-time answer into a standing watch. A developer should be able to ask what is blocking a build, inspect the specific files, then leave Ryvex to check for a change. The spider represents the saved mission. The work stays on the server after the tab closes.

![Original Kestrel crawler concept using four historical records](Kestrel.png)

## What the open-source release contains

Reviewed [queen-harness at b2087cc](https://github.com/crawlnet/queen-harness/tree/b2087cc4e4865537e248e5c9296ff93e4b966d44) using its full file tree, documentation and selected implementation files. This was a source review. I did not run the service, provide API keys or test production behavior.

| Component | Verified behavior | Ryvex design decision |
|---|---|---|
| [Question handling](https://github.com/crawlnet/queen-harness/blob/b2087cc4e4865537e248e5c9296ff93e4b966d44/packages/harness/src/ask.ts) and [routing](https://github.com/crawlnet/queen-harness/blob/b2087cc4e4865537e248e5c9296ff93e4b966d44/packages/harness/src/harness.ts) | Routes questions into specialized plans and prepares relevant evidence before asking the model. | Begin with three questions on an existing watch — what blocks this target, what changed since a prior observation, and which files match a second target. |
| [Research loop](https://github.com/crawlnet/queen-harness/blob/b2087cc4e4865537e248e5c9296ff93e4b966d44/packages/harness/src/brain.ts) and [plan guide](https://github.com/crawlnet/queen-harness/blob/b2087cc4e4865537e248e5c9296ff93e4b966d44/docs/HARNESS.md) | Restricts available tools by plan and allows up to four model tool-call rounds. Can issue a brief factual reply when synthesis fails and evidence exists. | Use explicit queries and templates at launch. An optional model can later paraphrase verified results within a fixed budget. |
| [Registry](https://github.com/crawlnet/queen-harness/blob/b2087cc4e4865537e248e5c9296ff93e4b966d44/packages/tools/src/registry.ts), [cache](https://github.com/crawlnet/queen-harness/blob/b2087cc4e4865537e248e5c9296ff93e4b966d44/packages/tools/src/cache.ts) and [budgets](https://github.com/crawlnet/queen-harness/blob/b2087cc4e4865537e248e5c9296ff93e4b966d44/packages/tools/src/limits.ts) | Validates tool inputs, shares identical in-flight work in process, caches results, enforces budgets and redacts outputs. | Deduplicate public source requests across workers in PostgreSQL. Keep private question context, evidence access and delivery preferences scoped to each workspace. |
| [Page reader](https://github.com/crawlnet/queen-harness/blob/b2087cc4e4865537e248e5c9296ff93e4b966d44/packages/harness/src/page.ts) | Reads a bounded HTTP response. It does not launch a browser for this tool. | Use PyPI Index JSON exclusively in the first version. New sources need a policy and an approved adapter. |
| [Background services](https://github.com/crawlnet/queen-harness/blob/b2087cc4e4865537e248e5c9296ff93e4b966d44/services/README.md) | One service tracks migration events. Another groups and ranks AI topics from X. The research tools read their outputs. | Keep scheduled collection separate from interactive questions. A question can use the latest successful data while a source is unavailable, with a stale warning. |
| [History](https://github.com/crawlnet/queen-harness/blob/b2087cc4e4865537e248e5c9296ff93e4b966d44/packages/harness/src/walletmem.ts) | Retains prior observations about wallet roles across investigations. | Keep dated project and target observations. Show exactly which file arrived, disappeared or changed eligibility. |
| [HTTP server](https://github.com/crawlnet/queen-harness/blob/b2087cc4e4865537e248e5c9296ff93e4b966d44/packages/harness/src/server.ts) | POST /v1/ask can stream step start/end events and a final answer. GET /health reports service availability. | Stream foreground steps only for actual work. Persistent watches require a separate scheduler, event store and notification process. |
| [Graph builder](https://github.com/crawlnet/queen-harness/blob/b2087cc4e4865537e248e5c9296ff93e4b966d44/packages/harness/src/clustermap.ts) and [visual formats](https://github.com/crawlnet/queen-harness/blob/b2087cc4e4865537e248e5c9296ff93e4b966d44/docs/BLOCKS.md) | Code supplies the wallet cluster nodes and links. Other formats include model-authored content. The client renders the blocks. | Derive every status, count, event and graph edge from authorized records. Never allow generated prose to author an evidence graph. |

The repository has an [MIT license](https://github.com/crawlnet/queen-harness/blob/b2087cc4e4865537e248e5c9296ff93e4b966d44/LICENSE). Keep its notice with any future reuse of licensed code. No third-party source or assets were incorporated here. I found no website renderer, animated crawler asset, public crawler ownership system or model-training pipeline in the checked tree. The public [reference page](https://crawlnets.network/) shows a terminal-style network and a spider mark. The [domain in the README](https://crawlnet.network/) returned Cloudflare error 1033 during review. I could not verify how those two domains relate or how the full crawler animation works.

## One journey to prototype

1. Choose four public packages and a target, then ask **“What’s blocking the upgrade?”** The first version can offer this as a quick action. Arbitrary natural language is optional.
2. Show **“3 of 4 projects have a matching wheel. Pyarrow 26.0.1 has no match for CPython 3.15.0 on Windows ARM64.”** The [19 December UTC snapshot](pypi-sample.csv) contains matching artifacts for DuckDB 2.0.1, NumPy 2.5.5 and pandas 3.1.2. This establishes file availability only.
3. Select the amber project node to open the required tags, examined release, source serial and [PyPI file list](https://pypi.org/project/pyarrow/26.0.1/#files). A follow-up comparison shows all four matched on Windows x64 in the same snapshot. Neither result proves installation.
4. Select **Watch this blocker**. Preview the difference between watching this exact release and following the highest eligible stable version. Save a private mission only after confirmation. Offer a separate public copy for followers.
5. On a confirmed transition, show the old and new evidence side by side and offer **Retry build** as a reminder. Never execute a user's build. Keep the separate whole-list alert contingent on all four current matches.

## Kestrel visual behavior

One spindly, eight-legged wireframe crawler owns the selected mission. Its distinctive folded V body identifies Ryvex. A different mission can have different facet angles and markings. Keep the spider's anatomy separate from the number of projects. Only labeled project markers count as data.

| State | Motion | Evidence |
|---|---|---|
| Waiting | Feet planted, optic still | Next scheduled check from the job queue |
| Request started | Leading legs reach toward the actual source once | Claimed job and start time |
| Unchanged | Brief return to rest | Successful observation without a change |
| Gap | Amber outline and a focusable project label | Specific unmet rule and observed version |
| Confirmed discovery | One mint pulse back to the body | Committed transition and source link |
| Failed or stale | Stop motion, show a clock and last success | Explicit error or missed freshness threshold |

Render the first version with SVG and simple joint rotations. Add Three.js only if a larger graph needs depth. Use the same authorized records for the visual and text list, honor reduced motion and retain a keyboard-accessible evidence view. Keep historical replay visibly labeled and physically separate from live alerts.

**Prototype acceptance test** — A user can ask about the four projects, verify the unmatched row, switch to x64, and save an ARM64 watch. A second user can follow a published copy. Replaying a later matching file creates one confirmed event. Replaying it twice causes no duplicate notice. Disconnecting interactive chat never stops a saved watch. No real emails are sent in the prototype.
