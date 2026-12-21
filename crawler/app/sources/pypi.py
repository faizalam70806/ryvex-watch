"""HTTPS metadata only. No distribution downloads and no redirects."""

import json
import time
from dataclasses import dataclass
from datetime import UTC, datetime
from email.utils import parsedate_to_datetime

import httpx
from packaging import utils
from packaging.version import Version

from app.domain.catalog import project

LIMIT = 16 * 1024 * 1024
AGENT = "Ryvex-Watch/0.2 (+https://github.com/faizalam70806)"


class SourceError(Exception):
    def __init__(self, reason, code=0, retry=0):
        super().__init__(reason)
        self.code = code
        self.retry = retry


@dataclass(frozen=True)
class Reply:
    code: int
    etag: str | None
    facts: dict | None


def normalize(name, doc):
    """Compact stable releases, retaining yanks, Python bounds and evidence."""
    if not isinstance(doc, dict) or project(doc.get("name")) != name:
        raise SourceError("Unexpected project")
    serial = doc["meta"]["_last-serial"]
    if (
        type(serial) is not int
        or not 0 <= serial <= 2_147_483_647
        or not isinstance(doc["files"], list)
    ):
        raise SourceError("Invalid registry metadata")
    versions = {}
    for f in doc["files"]:
        filename = f["filename"]
        if not isinstance(filename, str) or len(filename) > 512 or not filename.isprintable():
            raise SourceError("Invalid distribution filename")
        if not filename.endswith((".whl", ".tar.gz", ".zip")):
            continue
        try:
            if filename.endswith(".whl"):
                dist, version, _, _ = utils.parse_wheel_filename(filename)
            else:
                dist, version = utils.parse_sdist_filename(filename)
        except (utils.InvalidSdistFilename, utils.InvalidWheelFilename):
            # Old index entries can predate normalized filenames. A malformed
            # wheel with a recognizable version must not create a false gap.
            if not filename.endswith(".whl"):
                continue
            split = filename.split("-")
            if len(split) < 2:
                raise SourceError("Unrecognized wheel")
            dist, version = utils.canonicalize_name(split[0]), Version(split[1])
        if dist != name or version.is_prerelease or version.is_devrelease or version.local:
            continue
        yanked = f["yanked"]
        if not isinstance(yanked, (str, bool)):
            raise SourceError("Invalid withdrawal flag")
        release = versions.setdefault(str(version), {"available": False, "wheels": [], "withdrawn": 0})
        if yanked is not False:
            release["withdrawn"] += 1
            continue
        release["available"] = True
        if filename.endswith(".whl"):
            requires = f.get("requires-python")
            uploaded = f.get("upload-time")
            if requires is not None and (
                not isinstance(requires, str) or len(requires) > 512 or not requires.isprintable()
            ):
                raise SourceError("Invalid Python constraint metadata")
            if uploaded is not None and (
                not isinstance(uploaded, str) or len(uploaded) > 64 or not uploaded.isprintable()
            ):
                raise SourceError("Invalid upload metadata")
            release["wheels"].append([filename, requires, uploaded])
    if not versions:
        raise SourceError("No identifiable stable versions")
    for release in versions.values():
        release["wheels"].sort(key=lambda w: w[0])
    return {"serial": serial, "versions": versions}


def retry_delay(value):
    if not value:
        return 0
    try:
        if value.isdigit():
            return min(int(value), 253402300799 - int(time.time()) - 1)
        return max(0, int((parsedate_to_datetime(value) - datetime.now(UTC)).total_seconds()) + 1)
    except (ValueError, OverflowError, TypeError):
        return 300


def fetch(name, etag, client):
    url = f"https://pypi.org/simple/{project(name)}/"
    headers = {
        "User-Agent": AGENT,
        "Accept": "application/vnd.pypi.simple.v1+json",
        "Accept-Encoding": "gzip",
    }
    if etag:
        headers["If-None-Match"] = etag
    try:
        start = time.monotonic()
        with client.stream("GET", url, headers=headers, follow_redirects=False, timeout=12) as r:
            next_etag = r.headers.get("etag")
            if next_etag and (
                len(next_etag) > 256 or not next_etag.isascii() or not next_etag.isprintable()
            ):
                next_etag = None
            if r.status_code == 304 and etag:
                return Reply(304, next_etag or etag, None)
            if r.status_code != 200:
                raise SourceError(
                    f"PyPI HTTP {r.status_code}",
                    r.status_code,
                    retry_delay(r.headers.get("retry-after")),
                )
            if r.headers.get("content-type", "").split(";")[0] != "application/vnd.pypi.simple.v1+json":
                raise SourceError("Unexpected response type")
            raw = bytearray()
            for part in r.iter_bytes(64 * 1024):
                if len(raw) + len(part) > LIMIT or r.num_bytes_downloaded > 8 * 1024 * 1024:
                    raise SourceError("Index exceeds the safe size limit")
                if time.monotonic() - start > 25:
                    raise SourceError("Source timed out")
                raw.extend(part)
            return Reply(200, next_etag, normalize(name, json.loads(raw)))
    except httpx.HTTPError as exc:
        raise SourceError("Registry connection failed") from exc
    except (KeyError, TypeError, ValueError, AttributeError, RecursionError) as exc:
        raise SourceError("Unrecognized metadata") from exc
