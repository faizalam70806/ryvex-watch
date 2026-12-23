"""Bundle only the distributable project sources, demo and public sample."""

import argparse
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile, ZipInfo

from build import render

ROOT = Path(__file__).resolve().parent
FILES = [
    ".gitignore",
    "requirements-pg.txt",
    "Dockerfile",
    ".dockerignore",
    "init-pilot.sql",
    "init-web.sql",
    "init-worker.sql",
    "compose.yaml",
    "compose.beta.yaml",
    "start.sh",
    "session.sh",
    "desktop_login.py",
    "verify_postgres.py",
    "verify_release.py",
    "staging.py",
    "rehearse.py",
    "check_host.py",
    "hosted.py",
    "signin_check.py",
    "backup_container.py",
    "upgrade_probe.py",
    "upgrade_lab.py",
    "upgrade_compose.py",
    "deploy/staging.nginx.conf",
    "deploy/wheels/README.md",
    "deploy/linux-amd64-py312.lock",
    "start.cmd",
    "start-day1.sh",
    "start-day1.cmd",
    "requirements.txt",
    "requirements-dev.txt",
    "pyproject.toml",
    "README.md",
    "DAY-1.md",
    "Kestrel.html",
    "build.py",
    "bundle.py",
    "test_worker.py",
    "worker.py",
    "day-1-results.csv",
    "vendor/NOTICE.txt",
    "vendor/three.r128.min.js",
    "vendor/Gabarito.woff2",
    "vendor/JetBrainsMono-Regular.ttf",
    "vendor/SpaceGrotesk-Bold.ttf",
    "vendor/SpaceGrotesk-Medium.ttf",
]
TREES = {
    "app": {".png", ".sql", ".py", ".js", ".css", ".svg", ".html"},
    "docs": {".md"},
    "src": {".html", ".js", ".css"},
    "edition": {
        ".css",
        ".html",
        ".webp",
        ".js",
        ".json",
        ".md",
        ".png",
        ".py",
        ".svg",
        ".txt",
        ".xml",
        ".yml",
    },
    "migrations": {".py", ".mako"},
    "tests": {".py"},
}


def sources():
    yield ROOT.parent / "pypi-sample.csv"
    for entry in FILES:
        yield ROOT / entry
    for directory, allowed in TREES.items():
        for path in sorted((ROOT / directory).rglob("*")):
            if path.is_file() and path.suffix in allowed and not path.name.startswith("."):
                yield path


def write_bundle(filename):
    """Normalize checkout timestamps and file modes for repeatable release archives."""
    with ZipFile(filename, "x") as archive:
        for path in sources():
            if path.resolve() != path:
                raise ValueError("Symlinks are not supported")
            name = "Ryvex-Watch/" + path.relative_to(ROOT.parent).as_posix()
            member = ZipInfo(name)
            member.create_system = 3
            mode = (
                0o100755
                if name in ("Ryvex-Watch/crawler/start.sh", "Ryvex-Watch/crawler/start-day1.sh")
                else 0o100644
            )
            member.external_attr = mode << 16
            archive.writestr(member, path.read_bytes(), compress_type=ZIP_DEFLATED, compresslevel=9)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("output", type=Path, nargs="?", default=ROOT.parent / "Ryvex-Watch-Local.zip")
    filename = parser.parse_args().output
    if filename.suffix.lower() != ".zip":
        parser.error("Choose a new .zip file")
    if (ROOT / "Kestrel.html").read_text(encoding="utf-8") != render():
        parser.error("Kestrel.html is stale. Run python build.py before packaging.")
    write_bundle(filename)
    with ZipFile(filename) as archive:
        if archive.testzip():
            raise RuntimeError("Integrity check failed")
        print(filename, len(archive.namelist()), "files", filename.stat().st_size, "bytes")


if __name__ == "__main__":
    main()
