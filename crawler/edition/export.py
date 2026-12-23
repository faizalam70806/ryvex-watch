"""Copy only the public edition into a separate checkout. Recorded data stays untouched."""

import argparse
import shutil
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
FILES = [
    "app/__init__.py",
    "app/domain/__init__.py",
    "app/domain/catalog.py",
    "app/domain/evaluate.py",
    "app/sources/__init__.py",
    "app/sources/pypi.py",
    "app/web/static/mark.svg",
    "src/app.js",
    "src/layout.html",
    "src/live.js",
    "src/loop.js",
    "src/network.js",
    "src/spider.js",
    "src/style.css",
    "vendor/JetBrainsMono-Regular.ttf",
    "vendor/NOTICE.txt",
    "vendor/SpaceGrotesk-Bold.ttf",
    "vendor/SpaceGrotesk-Medium.ttf",
    "vendor/three.r128.min.js",
    "edition/__init__.py",
    "edition/alerts.json",
    "edition/announce.py",
    "edition/check.py",
    "edition/site.py",
    "edition/requirements.txt",
]
PLACED = {
    "edition/public/README.md": "README.md",
    "edition/public/ignore.txt": ".gitignore",
    "edition/public/patrol.yml": ".github/workflows/patrol.yml",
    "edition/public/wrong-result.yml": ".github/ISSUE_TEMPLATE/wrong-result.yml",
    "edition/public/package-request.yml": ".github/ISSUE_TEMPLATE/package-request.yml",
    "edition/public/config.yml": ".github/ISSUE_TEMPLATE/config.yml",
}


def export(destination):
    destination = Path(destination).resolve()
    if destination == ROOT or ROOT in destination.parents or destination in ROOT.parents:
        raise ValueError("Choose a separate checkout for the public edition")
    plan = {name: name for name in FILES} | PLACED
    for folder in ("web", "templates"):
        for path in sorted((ROOT / "edition" / folder).iterdir()):
            plan[f"edition/{folder}/{path.name}"] = f"edition/{folder}/{path.name}"
    for source, name in plan.items():
        target = destination / name
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(ROOT / source, target)
    return sorted(plan.values())


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("destination", type=Path)
    print(f"Copied {len(export(parser.parse_args().destination))} files")
