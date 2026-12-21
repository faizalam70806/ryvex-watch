#!/bin/sh
# Start a transient Linux user service for the local, SQLite-only edition.
set -eu
cd "$(dirname "$0")"
root=$(pwd -P)
unit=ryvex-watch.service
case "${1:-start}" in
  start)
    if systemctl --user is-active --quiet "$unit"; then
      printf '%s\n' 'Ryvex Watch is already running at http://127.0.0.1:8180/'
      exit 0
    fi
    if [ ! -x "$root/.venv/bin/python" ]; then
      printf '%s\n' 'Prepare the local environment with sh start.sh first, then stop it using Ctrl+C.' >&2
      exit 1
    fi
    "$root/.venv/bin/python" -c '
import socket
import app.web.server
with socket.socket() as check:
    check.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    try:
        check.bind(("127.0.0.1",8180))
    except OSError as exc:
        raise SystemExit(f"Port 8180 unavailable. Stop any existing terminal instance first. {exc}") from exc'
    systemd-run --user --unit="$unit" --collect --working-directory="$root" \
      --property=UnsetEnvironment=RYVEX_DATABASE_URL --property=UMask=0077 \
      --property=Restart=on-failure --property=RestartSec=10s \
      "$root/.venv/bin/python" -m app
    printf '%s\n' 'Starting Ryvex Watch on http://127.0.0.1:8180/ for this login session.'
    ;;
  login-enable|login-disable|login-status)
    exec python3 desktop_login.py "$1"
    ;;
  stop) systemctl --user stop "$unit" ;;
  status) systemctl --user status --no-pager "$unit" ;;
  *) echo 'Run sh session.sh [start|status|stop|login-enable|login-disable|login-status]' >&2; exit 2 ;;
esac
