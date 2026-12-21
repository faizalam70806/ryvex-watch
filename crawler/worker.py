"""Kestrel's local, allowlisted metadata crawler. Never fetches distributions."""

import json
import sqlite3
import threading
import time
from datetime import UTC, datetime
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib import error, request

from packaging import tags, utils
from packaging.specifiers import SpecifierSet

ROOT = Path(__file__).resolve().parent
NAMES = frozenset(
    [
        "numpy",
        "pyarrow",
        "duckdb",
        "pandas",
        "scipy",
        "numba",
        "orjson",
        "lxml",
        "grpcio",
        "pillow",
        "fastapi",
        "pygame",
    ]
)
TARGETS = {
    f"cp3{minor}-{platform}": (minor, platform)
    for minor in (14, 15)
    for platform in ("win_amd64", "win_arm64")
}
MAX_BYTES = 16 * 1024 * 1024
TTL = 600
PORT = 8178


def summarize(name, index):
    """Select the highest retained stable release before matching a target."""
    if utils.canonicalize_name(index["name"]) != name:
        raise ValueError("Project mismatch")
    newest, wheels = None, []
    for row in index["files"]:
        if row["yanked"] is not False:
            continue
        filename = row["filename"]
        if not filename.endswith((".whl", ".tar.gz", ".zip")):
            continue
        try:
            if filename.endswith(".whl"):
                project, version, _, _ = utils.parse_wheel_filename(filename)
            else:
                project, version = utils.parse_sdist_filename(filename)
        except (utils.InvalidWheelFilename, utils.InvalidSdistFilename):
            # Legacy distributions can predate normalized metadata.
            continue
        if project != name or version.is_prerelease or version.is_devrelease:
            continue
        if newest is None or version > newest:
            newest, wheels = version, []
        if newest == version and filename.endswith(".whl"):
            wheels.append([filename, row.get("requires-python")])
    if newest is None:
        raise ValueError("No stable release")
    return {"version": str(newest), "wheels": sorted(wheels), "serial": index["meta"]["_last-serial"]}


def match(summary, target):
    minor, platform = TARGETS[target]
    interpreter = f"cp3{minor}"
    allowed = set(tags.cpython_tags((3, minor), [interpreter], [platform]))
    allowed.update(tags.compatible_tags((3, minor), interpreter, [platform]))
    for filename, requires in summary["wheels"]:
        if utils.parse_wheel_filename(filename)[3].isdisjoint(allowed):
            continue
        if SpecifierSet(requires or "").contains(f"3.{minor}.0"):
            return filename
    return None


class NoRedirect(request.HTTPRedirectHandler):
    def redirect_request(self, *args):
        return None


def fetch(name, etag):
    headers = {
        "Accept": "application/vnd.pypi.simple.v1+json",
        "User-Agent": "Ryvex-Watch/0.1 (+https://github.com/faizalam70806)",
    }
    if etag:
        headers["If-None-Match"] = etag
    req = request.Request(f"https://pypi.org/simple/{name}/", headers=headers)
    try:
        response = request.build_opener(NoRedirect).open(req, timeout=12)
    except error.HTTPError as exc:
        if exc.code == 304:
            exc.close()
            return None, etag
        raise
    with response:
        if response.headers.get_content_type() != "application/vnd.pypi.simple.v1+json":
            raise ValueError("Unexpected metadata format")
        raw = response.read(MAX_BYTES + 1)
        if len(raw) > MAX_BYTES:
            raise ValueError("Metadata exceeds limit")
        return summarize(name, json.loads(raw)), response.headers.get("ETag")


class Crawler:
    def __init__(self, path, load=fetch):
        self.lock = threading.Lock()
        self.db = sqlite3.connect(path, check_same_thread=False)
        self.db.execute("""CREATE TABLE IF NOT EXISTS latest (
            name TEXT PRIMARY KEY, checked REAL, etag TEXT, facts TEXT)""")
        self.load = load
        self.after = 0

    def scan(self, name, target):
        if name not in NAMES or target not in TARGETS:
            raise ValueError("Outside approved network")
        # One shared request lane prevents overlapping tabs from duplicating work.
        with self.lock:
            row = self.db.execute(
                "SELECT checked,etag,facts FROM latest WHERE name=?", (name,)
            ).fetchone()
            checked, etag, payload = row or (0, None, None)
            facts = json.loads(payload) if payload else None
            source = "cache"
            if facts is None or not 0 <= time.time() - checked < TTL:
                delay = self.after - time.monotonic()
                if delay > 1.1:
                    raise RuntimeError("Upstream cooldown")
                if delay > 0:
                    time.sleep(delay)
                self.after = time.monotonic() + 1
                try:
                    fresh, etag = self.load(name, etag)
                except error.HTTPError as exc:
                    if exc.code in (403, 429, 503):
                        retry = exc.headers.get("Retry-After", "")
                        self.after = time.monotonic() + max(60, int(retry) if retry.isdigit() else 300)
                    raise
                if fresh is None and facts is None:
                    raise ValueError("304 without baseline")
                source = "304" if fresh is None else "200"
                facts = fresh if fresh is not None else facts
                checked = time.time()
                with self.db:
                    self.db.execute(
                        "INSERT OR REPLACE INTO latest VALUES (?,?,?,?)",
                        (name, checked, etag, json.dumps(facts)),
                    )
            return {
                "project": name,
                "target": target,
                "version": facts["version"],
                "file": match(facts, target),
                "serial": facts["serial"],
                "wheelCount": len(facts["wheels"]),
                "source": source,
                "checked": datetime.fromtimestamp(checked, UTC).isoformat(timespec="seconds"),
            }


class Handler(BaseHTTPRequestHandler):
    def send(self, code, obj, kind="application/json"):
        body = obj if isinstance(obj, bytes) else json.dumps(obj).encode()
        self.send_response(code)
        self.send_header("Content-Type", kind)
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header(
            "Content-Security-Policy",
            "default-src 'none'; script-src 'unsafe-inline'; style-src 'unsafe-inline'; font-src data:; connect-src 'self'; frame-ancestors 'none'",
        )
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        try:
            self.wfile.write(body)
        except (BrokenPipeError, ConnectionResetError):
            pass

    def do_GET(self):
        if self.headers.get("Host") != f"127.0.0.1:{PORT}":
            return self.send(403, {})
        if self.path in ("/", "/demo"):
            page = (ROOT / "Kestrel.html").read_bytes()
            if self.path == "/":
                page = page.replace(b'<html lang="en">', b'<html lang="en" data-worker="local">', 1)
            return self.send(200, page, "text/html; charset=utf-8")
        if self.path == "/favicon.ico":
            return self.send(204, b"")
        self.send(404, {})

    def do_POST(self):
        if (
            self.headers.get("Host") != f"127.0.0.1:{PORT}"
            or self.headers.get("Origin") != f"http://127.0.0.1:{PORT}"
            or self.headers.get("X-Kestrel") != "scan"
        ):
            return self.send(403, {})
        bits = self.path.split("/")
        if (
            len(bits) != 5
            or bits[:3] != ["", "api", "scan"]
            or bits[3] not in NAMES
            or bits[4] not in TARGETS
        ):
            return self.send(404, {"error": "Unknown project or target"})
        try:
            result = self.server.crawler.scan(bits[3], bits[4])
        except error.HTTPError as exc:
            return self.send(502, {"error": f"PyPI HTTP {exc.code}"})
        except RuntimeError:
            return self.send(503, {"error": "Source cooldown. Retry later."})
        except (OSError, ValueError, TypeError, KeyError, sqlite3.Error):
            return self.send(502, {"error": "No verified result. Check connectivity or metadata."})
        self.send(200, result)


if __name__ == "__main__":
    with ThreadingHTTPServer(("127.0.0.1", PORT), Handler) as server:
        server.crawler = Crawler(ROOT / "kestrel.sqlite3")
        print(f"Kestrel ready at http://127.0.0.1:{PORT}/", flush=True)
        server.serve_forever()
