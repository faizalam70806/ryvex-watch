"""Optional desktop login for an existing local Linux operator installation."""

import argparse
import os
import sys
from pathlib import Path
from tempfile import NamedTemporaryFile

ROOT = Path(__file__).resolve().parent


def launcher(root):
    # Escape desktop Exec syntax first, then the desktop-entry string encoding.
    script = str(root / "session.sh")
    if not root.is_absolute() or any(ord(ch) < 32 for ch in script):
        raise ValueError("Choose an absolute installation path without control characters.")
    arg = "".join("\\" + ch if ch in '\\"$`' else ch for ch in script)
    arg = arg.replace("%", "%%").replace("\\", "\\\\")
    return (
        "[Desktop Entry]\n"
        "Type=Application\n"
        "Name=Ryvex Watch\n"
        "Comment=Start the local crawler for this login session\n"
        f'Exec=/bin/sh "{arg}" start\n'
        "Terminal=false\n"
        "X-Ryvex-Managed=true\n"
    ).encode()


def configure(action, root, config):
    if not config.is_absolute():
        raise ValueError("The desktop configuration directory must be absolute.")
    path = config / "autostart" / "ryvex-watch.desktop"
    expected = launcher(root)
    if path.is_symlink() or (path.exists() and (not path.is_file() or path.read_bytes() != expected)):
        raise ValueError(f"Different or modified launcher. Review it manually at {path}")
    if action == "login-enable" and not path.exists():
        if not (root / "session.sh").is_file() or not os.access(root / ".venv/bin/python", os.X_OK):
            raise ValueError("Run sh start.sh first to prepare this installation.")
        path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
        with NamedTemporaryFile(dir=path.parent) as staged:
            staged.write(expected)
            staged.flush()
            os.fsync(staged.fileno())
            os.link(staged.name, path)
    elif action == "login-disable" and path.exists():
        path.unlink()
    return path


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=["login-enable", "login-disable", "login-status"])
    args = parser.parse_args()
    if sys.platform != "linux":
        parser.error("Desktop login requires Linux, XDG autostart and a systemd user manager.")
    config = Path(os.environ.get("XDG_CONFIG_HOME") or Path.home() / ".config")
    try:
        path = configure(args.action, ROOT, config)
    except (ValueError, OSError) as exc:
        parser.error(str(exc))
    print("Desktop login launcher", "present" if path.exists() else "absent", path)
    print("The running session is unchanged.")


if __name__ == "__main__":
    main()
