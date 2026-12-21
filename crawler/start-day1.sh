#!/bin/sh
set -eu
cd "$(dirname "$0")"
# Prefer an existing interpreter with the tested dependency.
for bin in .venv/bin/python python3 "$HOME/.cache/codex-runtimes/codex-primary-runtime/dependencies/python/bin/python"; do
  if "$bin" -c "import packaging; assert packaging.__version__=='26.4'" 2>/dev/null; then
    exec "$bin" worker.py
  fi
done
python3 -m venv .venv
.venv/bin/python -m pip install --only-binary=:all: -r requirements.txt
exec .venv/bin/python worker.py
