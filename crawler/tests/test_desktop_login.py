"""Only disposable paths are used for these launcher checks."""

import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

from desktop_login import ROOT, configure, launcher


def test_login_shell_commands_are_opt_in(tmp_path):
    if sys.platform != "linux" or not shutil.which("sh"):
        pytest.skip("needs a POSIX shell")
    root = tmp_path / "Ryvex Watch — exercise"
    root.mkdir()
    for filename in ("desktop_login.py", "session.sh"):
        shutil.copy2(ROOT / filename, root)
    config = tmp_path / "settings"
    target = config / "autostart" / "ryvex-watch.desktop"

    def run(action, success=True):
        result = subprocess.run(
            ["sh", "session.sh", action],
            cwd=root,
            env={"PATH": os.environ["PATH"], "HOME": str(tmp_path), "XDG_CONFIG_HOME": str(config)},
            capture_output=True,
            text=True,
            check=False,
        )
        assert (result.returncode == 0) == success, result.stderr
        return result.stdout

    assert "absent" in run("login-status")
    assert not config.exists()
    run("login-enable", False)
    assert not config.exists()
    python = root / ".venv/bin/python"
    python.parent.mkdir(parents=True)
    python.symlink_to("/bin/sh")
    assert "present" in run("login-enable")
    first = target.stat()
    assert first.st_mode & 0o777 == 0o600
    assert target.read_bytes() == launcher(root)
    assert "present" in run("login-enable")
    assert target.stat().st_ino == first.st_ino
    if shutil.which("desktop-file-validate"):
        subprocess.run(["desktop-file-validate", target], check=True)
    assert "absent" in run("login-disable")
    assert "absent" in run("login-disable")
    assert not target.exists()


def test_never_replace_another_launcher(tmp_path):
    target = tmp_path / "autostart/ryvex-watch.desktop"
    target.parent.mkdir()
    target.write_text("existing")
    for action in ("login-enable", "login-disable"):
        with pytest.raises(ValueError, match="modified"):
            configure(action, tmp_path, tmp_path)
    assert target.read_text() == "existing"
    if os.name == "posix":
        target.unlink()
        target.symlink_to(tmp_path / "elsewhere")
        with pytest.raises(ValueError, match="modified"):
            configure("login-disable", tmp_path, tmp_path)
        assert target.is_symlink()


def test_launcher_path_escaping():
    root = Path('/tmp/Watch 100% "example" $HOME')
    if os.name != "posix":
        pytest.skip("Linux paths")
    data = launcher(root)
    assert b"100%%" in data and b"\\\\$HOME" in data
    assert b"RYVEX_DATABASE_URL" not in data
    with pytest.raises(ValueError):
        launcher(Path("/tmp/unsafe\nName=Other"))
    with pytest.raises(ValueError):
        configure("login-enable", root, Path("relative"))
