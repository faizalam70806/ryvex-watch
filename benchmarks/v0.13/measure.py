"""Run the workload in an extracted Ryvex release with a throwaway socket-only cluster."""

import csv
import hashlib
import json
import os
import subprocess
import sys
from pathlib import Path
from tempfile import TemporaryDirectory
from zipfile import ZipFile

HERE = Path(__file__).resolve().parent
BUNDLE = HERE.parents[1] / "Ryvex-Watch-v0.13.zip"
EXPECTED = "b2fc9f52955eb0f2575deca0cdb27947ae25f17d26fb1529baf675bebf4d0f91"


if "--release" in sys.argv[2:]:
    if "--candidate" in sys.argv[2:]:
        raise SystemExit("Use either --release or --candidate.")
    BUNDLE = HERE.parents[1] / "Ryvex-Watch-v0.14.zip"
    EXPECTED = "dab385166a19a86b789c55691d937eae49c2ffd54f276bc540adfbcb44f2ab3b"


def main():
    if hashlib.sha256(BUNDLE.read_bytes()).hexdigest() != EXPECTED:
        raise SystemExit("Use the verified release archive.")
    with TemporaryDirectory(prefix="ryvex-bench-") as temp:
        with ZipFile(BUNDLE) as z:
            z.extractall(temp)
        root = Path(temp) / "Ryvex-Watch" / "crawler"
        if "--candidate" in sys.argv[2:]:
            for file in ("domain/missions.py", "jobs/worker.py"):
                (root / "app" / file).write_bytes(
                    (HERE / "candidate" / Path(file).name).read_bytes()
                )
        # Replace only the scale test in the temporary copy, retaining the stock
        # launcher's role provisioning and teardown and all application code.
        (root / "tests/test_scale.py").write_bytes(
            (
                HERE / ("private.py" if "--private" in sys.argv[2:] else "workload.py")
            ).read_bytes()
        )
        run = subprocess.run(
            [sys.executable, "verify_postgres.py", "--scale"],
            cwd=root,
            env={k: v for k, v in os.environ.items() if k != "PYTHONPATH"},
            capture_output=True,
            text=True,
            check=False,
        )
        if run.returncode:
            print(run.stdout[-1800:], run.stderr[-500:], file=sys.stderr)
            raise SystemExit(run.returncode)
        rows = [
            json.loads(line.split("RYVEX_RESULT=", 1)[1])
            for line in run.stdout.splitlines()
            if "RYVEX_RESULT=" in line
        ]
        assert len(rows) == 9
        assert "server stopped" in run.stdout
    output = Path(sys.argv[1])
    with output.open("x", encoding="utf-8", newline="") as fh:
        writer = csv.DictWriter(fh, fieldnames=rows[0])
        writer.writeheader()
        writer.writerows(rows)
    print(output.read_text())


if __name__ == "__main__":
    main()
