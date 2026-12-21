#!/bin/sh
set -eu
cd "$(dirname "$0")"
if [ ! -x .venv/bin/python ]; then
  python3 -m venv .venv
fi
.venv/bin/python -m pip install --only-binary=:all: --disable-pip-version-check -r requirements.txt
exec .venv/bin/python -m app "$@"
