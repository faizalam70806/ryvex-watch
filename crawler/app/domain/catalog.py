"""Bounded rules for the first public registry. No arbitrary hosts or URLs."""

import re
from dataclasses import dataclass
from functools import lru_cache

from packaging import tags
from packaging.specifiers import SpecifierSet
from packaging.utils import canonicalize_name

PROJECTS = tuple(
    sorted(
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
            "cryptography",
            "llvmlite",
            "matplotlib",
            "opencv-python",
            "polars-runtime-32",
            "psycopg-binary",
            "pydantic-core",
            "pygame-ce",
            "requests",
            "scikit-learn",
            "sqlalchemy",
            "uvicorn",
        ]
    )
)
NETWORK = (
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
)
TARGETS = {
    f"cp3{minor}-{arch}": f"Python 3.{minor}.0 · Windows {cpu}"
    for minor in (15, 14)
    for arch, cpu in (("win_arm64", "ARM64"), ("win_amd64", "x64"))
}
DEFAULT = next(iter(TARGETS))
CADENCES = {21600: "Every 6 hours", 43200: "Every 12 hours", 86400: "Daily"}
RULE = re.compile(r"(==|>=|<=|>|<)([0-9]{1,6}(?:\.[0-9]{1,6}){0,3})")


@lru_cache
def tag_set(target):
    if target not in TARGETS:
        raise ValueError("Unsupported interpreter or CPU")
    cp, platform = target.split("-")
    minor = int(cp[3:])
    supported = list(tags.cpython_tags((3, minor), [cp], [platform]))
    supported.extend(tags.compatible_tags((3, minor), cp, [platform]))
    return {tag: rank for rank, tag in reversed(list(enumerate(supported)))}, f"3.{minor}.0"


def project(value):
    if not isinstance(value, str) or len(value) > 80:
        raise ValueError("Choose an approved project")
    value = canonicalize_name(value.strip())
    if value not in PROJECTS:
        raise ValueError("Choose an approved project")
    return value


def constraint(value):
    if not isinstance(value, str) or len(value) > 64:
        raise ValueError("Use a short version rule")
    parts = [x.strip() for x in value.split(",")] if value.strip() else []
    if len(parts) > 2 or not all(RULE.fullmatch(x) for x in parts):
        raise ValueError("Use an exact version like ==2.0.1 or bounds like >=2,<3")
    if len(parts) == 2 and {s[0] for s in parts} != {"<", ">"}:
        raise ValueError("Use a lower and an upper bound")
    spec = SpecifierSet(",".join(parts))
    if spec.is_unsatisfiable():
        raise ValueError("The version bounds do not overlap")
    return str(spec)


@dataclass(frozen=True)
class Plan:
    name: str
    target: str
    rules: dict[str, str]
    cadence: int = 21600

    @classmethod
    def parse(cls, data):
        if not isinstance(data, dict):
            raise ValueError("Enter mission details")  # noqa: TRY004
        name = data.get("name")
        if not isinstance(name, str) or not (1 <= len(name.strip()) <= 48) or not name.isprintable():
            raise ValueError("Use a name between 1 and 48 characters")
        target = data.get("target")
        cadence = data.get("cadence", 21600)
        if not isinstance(target, str) or target not in TARGETS:
            raise ValueError("Choose a target from the list")
        if type(cadence) is not int or cadence not in CADENCES:
            raise ValueError("Choose a valid interval")
        raw = data.get("rules")
        if not isinstance(raw, dict) or not 1 <= len(raw) <= len(PROJECTS):
            raise ValueError("Choose one or more projects")
        rules = {project(k): constraint(v) for k, v in raw.items()}
        if len(rules) != len(raw):
            raise ValueError("Remove repeated project names")
        return cls(name.strip(), target, rules, cadence)
