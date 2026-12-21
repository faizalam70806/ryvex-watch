"""Assemble the portable demo. Python standard library only."""

import base64
import csv
import json
from pathlib import Path

root = Path(__file__).resolve().parent


def read(file):
    return (root / file).read_text(encoding="utf-8")


def render():
    data = {}
    with (root.parent / "pypi-sample.csv").open(encoding="utf-8") as fh:
        for r in csv.DictReader(fh):
            key = (r["project"], r["target"])
            assert all(x.isdigit() for x in r["version"].split("."))
            version = tuple(map(int, r["version"].split(".")))
            if key not in data or data[key][0] < version:
                data[key] = (version, r)
    records = {}
    for (name, target), (_, r) in data.items():
        records.setdefault(name, {})[target] = [
            r["version"],
            r["matching_wheel_or_status"],
            r["project_serial"],
        ]
    assert len(records) == 24 and all(len(v) == 4 for v in records.values())
    css = read("src/style.css")
    for font in (root / "vendor").glob("*.ttf"):
        css = css.replace(
            font.name, "data:font/ttf;base64," + base64.b64encode(font.read_bytes()).decode()
        )
    js = (
        read("vendor/three.r128.min.js")
        + ';\n(()=>{\n"use strict";\nconst catalogue='
        + json.dumps(records)
        + ";\n"
    )
    for part in ["live", "app", "spider", "network", "loop"]:
        js += read("src/" + part + ".js") + "\n"
    js += "})();"
    out = (
        read("src/layout.html")
        .replace("/*css*/", css)
        .replace("/*js*/", js)
        .replace("<!--license-->", "<!--\n" + read("vendor/NOTICE.txt") + "\n-->")
    )
    return out


if __name__ == "__main__":
    (root / "Kestrel.html").write_text(render(), encoding="utf-8", newline="\n")
