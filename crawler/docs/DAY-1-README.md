# Ryvex Watch · Kestrel Day 1

## Start the local crawler

Run `./start-day1.sh` on Linux or macOS, or `start-day1.cmd` on Windows, from this folder. Use Python 3.11 or later with venv. The launcher installs packaging 26.4 into a local environment if needed. Open [Kestrel](http://127.0.0.1:8178/) in a browser on the same computer. Leave the terminal open until finished. Stop the server with Ctrl+C.

The green **PyPI worker** badge identifies the local version. The spider requests approved project metadata as it arrives at a node. FETCH records an actual worker response from PyPI. CACHE reuses a recent result. After ten minutes the worker rechecks using an ETag when available. MATCH and GAP concern only the presence of a suitable prebuilt wheel. A red failed check is excluded from both. Selecting a checked project shows the observation time and a link to verify it. Use the selector below Kestrel to switch targets.

The worker saves the last successful metadata per project in `kestrel.sqlite3`. It does not run unattended, install scanned packages, share accounts or accept other websites. This local server is for one machine only. Run `python -m unittest -v test_worker` with the dependency installed for the offline worker tests.

The first successful checks are summarized in [day-1-results.csv](../day-1-results.csv). This file records worker observations, separate from both the current cache and the earlier animation demo.

## Offline mode

Open **Kestrel.html** in a modern browser. It contains Three.js r128, two type families, the project records, and the whole scene. It works from disk. Audio is opt-in. If the browser requests reduced motion, press Resume to begin.

## Try it

- Click a pending package to redirect Kestrel during a patrol. A previously checked package opens its evidence. When paused, click a package and choose Scan now.
- Drag empty space to rotate the camera. Wheel or pinch to zoom. The four corners button toggles a view of all 12 projects. The reticle restores the camera.
- Change the target under Kestrel to start a fresh patrol with another Python version and Windows architecture. Space toggles playback outside a focused control. R restarts. The clock follows the speed selector.
- Scroll up in the terminal to inspect past activity, or copy its recent events. Click the snapshot label for help.

## Offline data and limitations

This is a local simulation on public PyPI metadata captured on 19 December 2026 UTC. The animated event stream is generated during playback. In offline mode no worker, account, cloud backend or live requests are involved. Only opening an explicit PyPI evidence link visits a remote site. Graph edges are visual web strands, not dependency relationships or measured network traffic.

The build selects the highest retained numeric version per project and target from the supplied research sample. It reads the recorded filename or NO_MATCH flag when the spider completes a check. The underlying study intersected standard CPython platform tags with file metadata. No installation, dependency resolution or package execution occurs. Results cannot establish runtime compatibility.

## Source

Run `python3 build.py` here to regenerate the single-file version. The included CSV must stay one directory above build.py. No package installation is required.

- src/app.js holds the patrol state machine, clock, target selector, recorded results and log.
- src/spider.js creates the articulated Three.js geometry, inverse kinematics and projected fallback.
- src/network.js projects the web and node controls through the same orthographic camera.
- src/loop.js handles pointer interaction and the fixed maximum simulation step.
- vendor/NOTICE.txt includes Three.js and font notices.

## Checks

On a fresh uninterrupted patrol each target produced 12 distinct checks and a stop. Match/gap totals were 8/4 on 3.15 ARM64, 9/3 on 3.14 ARM64 and 11/1 on both x64 targets. A checked node can be explicitly rescanned without incrementing the distinct count.

## Visual review

| Concept | First render | Adjustment or check |
|---|---|---|
| Eight long articulated legs | Upper shins foreshortened in side headings | Increased the default elevation and adjusted tibia length |
| Visible V on the carapace | A project label could cross it during motion | Hid intersecting passive labels and moved the initial rear node |
| Amber gap and mint results | Each state lit up only after the scan | Verified the NumPy and PyArrow transitions in successive frames |
| A visible scan path | Foreshortened on arrival | Increased the stop distance and retained the scan cone and rings |
| Legible terminal | Resizing could strand the viewport on stale entries | Follow the latest visible entry after resizing |
| Portable layout | The evidence panel could cover the spider on narrow displays | Redirect with a temporary target message on mobile |
