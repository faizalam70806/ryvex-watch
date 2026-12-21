"""Keep the disconnected beta build aligned with normal runtime requirements."""

import re
from pathlib import Path

from packaging.requirements import Requirement
from packaging.utils import canonicalize_name

ROOT = Path(__file__).resolve().parents[1]


def test_locked_wheels_match_runtime_requirements():
    locked = {}
    for line in (ROOT / "deploy/linux-amd64-py312.lock").read_text().splitlines():
        if not line or line.startswith("#"):
            continue
        pin, digest = line.split(" --hash=sha256:")
        assert re.fullmatch("[0-9a-f]{64}", digest), pin
        requirement = Requirement(pin)
        name = canonicalize_name(requirement.name)
        assert name not in locked, name
        assert re.fullmatch(r"==[\w.+-]+", str(requirement.specifier)), pin
        locked[name] = requirement

    for path in ("requirements.txt", "requirements-pg.txt"):
        for line in (ROOT / path).read_text().splitlines():
            if not line or line.startswith(("#", "-r ")):
                continue
            direct = Requirement(line)
            assert locked[canonicalize_name(direct.name)] == direct
