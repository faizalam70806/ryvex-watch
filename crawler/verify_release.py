"""Verify a matching Ryvex release in a temporary installation, never the desktop workspace."""

import argparse
import hashlib
import os
import posixpath
import re
import subprocess
import sys
from pathlib import Path
from tempfile import TemporaryDirectory
from urllib.parse import unquote, urlsplit
from zipfile import BadZipFile, ZipFile

from bundle import ROOT, sources


def manifest():
    files = {}
    for path in sources():
        if not path.is_file() or path.resolve() != path:
            raise ValueError("Expected a regular source file without symlinks.")
        name = "Ryvex-Watch/" + path.relative_to(ROOT.parent).as_posix()
        if name in files:
            raise ValueError("Duplicate source entry.")
        files[name] = path
    return files


def verify(archive, files, destination=None):
    """Compare every member with local sources before executing anything from the bundle."""
    if len(archive.namelist()) != len(files) or set(archive.namelist()) != set(files):
        raise ValueError("Release manifest differs from the checkout or has duplicate entries.")
    links = 0
    for name, path in files.items():
        data = path.read_bytes()
        if archive.getinfo(name).file_size != len(data) or archive.read(name) != data:
            raise ValueError(f"Release content differs from the checkout at {name}")
        if destination:
            out = destination / name
            out.parent.mkdir(parents=True, exist_ok=True)
            out.write_bytes(data)
        if name.endswith(".md"):
            for href in re.findall(r"\]\(([^)]+)\)", data.decode("utf-8")):
                ref = urlsplit(href.strip("<>"))
                if ref.scheme or ref.netloc or not ref.path:
                    continue
                dest = posixpath.normpath(posixpath.join(posixpath.dirname(name), unquote(ref.path)))
                if dest not in files:
                    raise ValueError(f"Unresolved relative file link in {name}")
                links += 1
    return links


def clean_environment():
    # pytest and database overrides must not reroute a disposable run into an existing install.
    return {
        k: v for k, v in os.environ.items() if not k.startswith(("RYVEX_", "PG", "PYTEST_", "ALEMBIC_"))
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--archive",
        type=Path,
        help="Compare an existing ZIP to this checkout. Otherwise build a temporary one.",
    )
    parser.add_argument(
        "--staging",
        action="store_true",
        help="Also run isolated PostgreSQL, proxy, restore and scale tests",
    )
    parser.add_argument("--browser", type=Path, help="Sandboxed Chromium executable for --staging")
    opts = parser.parse_args()
    if opts.browser and (
        not opts.staging or not opts.browser.is_absolute() or not opts.browser.is_file()
    ):
        parser.error("Use --staging --browser /absolute/path/to/chromium")
    env = clean_environment()
    with TemporaryDirectory(prefix="ryvex-release-") as folder:
        directory = Path(folder)
        target = opts.archive or directory / "candidate.zip"
        if not opts.archive:
            subprocess.run([sys.executable, "bundle.py", target], check=True, env=env, cwd=ROOT)
        with ZipFile(target) as archive:
            files = manifest()
            links = verify(archive, files, directory)
            print(f"Verified {len(files)} files and {links} relative documentation links.", flush=True)
        print("ZIP SHA-256", hashlib.sha256(target.read_bytes()).hexdigest(), flush=True)
        project = directory / "Ryvex-Watch" / "crawler"

        def run(*args):
            subprocess.run([sys.executable, *args], cwd=project, env=env, check=True)

        demo = project / "Kestrel.html"
        before = demo.read_bytes()
        run("build.py")
        if demo.read_bytes() != before:
            raise ValueError("The rebuilt Kestrel demo differs from the release.")
        run("-m", "app.db.migrate")
        run("-m", "unittest", "test_worker")
        run("-m", "pytest", "-q", "--tb=short")
        if opts.staging:
            browser = ["--browser", str(opts.browser)] if opts.browser else []
            run("verify_postgres.py", "--staging", *browser)
            run("verify_postgres.py", "--scale")
        print("Release checks passed.", flush=True)


if __name__ == "__main__":
    try:
        main()
    except subprocess.CalledProcessError as error:
        sys.exit(error.returncode)
    except (BadZipFile, OSError, ValueError) as error:
        sys.exit(str(error))
