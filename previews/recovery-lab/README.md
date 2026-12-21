# Ryvex Recovery Lab

Open [the interactive HTML](../Ryvex-Recovery-Lab.html) locally in Chromium. This single file works offline. The exercise starts at 2× playback speed. Press **Resume** if your device requests reduced motion. The speed control affects movement only.

1. Watch the four-package scan. PyArrow receives a simulated rate limit. The three matching sample files stay visible. The failure is excluded from the gap count.
2. Choose **Skip 60 s**, then **Retry 1**. This controls the exercise clock only. A live patrol always obeys the worker's retry window.
3. Choose **Inspect gap**. The supplied PyArrow example is an x64 file and the requested CPU is ARM64. Switch the activity filter to **Worker only** to review the events. The circular arrow replays the exercise.

## Evidence and limits

The builder reads four wheel filenames, Python constraints and project serials from the dated [public sample](../../pypi-sample.csv). It selects an ARM64 example for DuckDB, NumPy and pandas and an x64 example for PyArrow. Each package has one file in this exercise. The limited sample cannot establish current package availability.

Ryvex's actual worker processes synthetic replies against a fresh disposable SQLite database. It checks a simulated HTTP 429 with a 60-second wait, rejects an early worker claim, then records recovery. The file embeds those outcomes and worker events. Clicking a node replays its sample without contacting the internet. Worker rows appear once per exercise. The terminal clock shows elapsed playback time plus the simulated skip. No live workspace, cookies or private records are embedded.

## Rebuild

Keep this directory at `Ryvex-Watch/previews/recovery-lab` beside the v0.13 source distribution. Use the crawler's Python environment with its normal requirements installed.

```sh
python build_lab.py
python verify_lab.py /usr/bin/brave-browser
```

The second command also needs Playwright and a sandboxed Chromium executable. It runs in isolated offline profiles, exercises both control paths and saves previews outside this folder. Only the generated HTML is needed to try the exercise.
