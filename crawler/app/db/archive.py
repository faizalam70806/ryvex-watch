"""Shared PostgreSQL archive pipeline for native and Docker operators."""

import os
import re
import subprocess
import tempfile
from contextlib import contextmanager

EXCLUDED = ("credentials", "login_flows", "request_windows")
OWNER = "ryvex_app"


@contextmanager
def encrypted_output(recipient, output):
    if not re.fullmatch(r"age1[a-z0-9]{58}", recipient):
        raise ValueError("Use one native age public recipient")
    if output.suffix != ".age":
        raise ValueError("Use a new output path ending in .age")
    if output.exists():
        raise FileExistsError(output)
    with tempfile.NamedTemporaryFile(dir=output.parent, prefix=".ryvex-", suffix=".age") as tmp:
        yield tmp
        tmp.flush()
        os.fsync(tmp.fileno())
        os.link(tmp.name, output)


def write_dump(database, recipient, output, *, prefix=()):
    args = [
        *prefix,
        "pg_dump",
        "-w",
        "-U",
        OWNER,
        "--format=custom",
        "--no-acl",
        "--no-owner",
        *("--exclude-table-data=public." + name for name in EXCLUDED),
        "-d",
        database,
    ]
    # Never publish an incomplete file. pg_dump and age must both succeed.
    with (
        encrypted_output(recipient, output) as tmp,
        subprocess.Popen(args, stdout=subprocess.PIPE) as dump,
    ):
        try:
            subprocess.run(
                ["age", "--encrypt", "--recipient", recipient],
                stdin=dump.stdout,
                stdout=tmp,
                check=True,
            )
        finally:
            dump.stdout.close()
        if dump.wait() != 0:
            raise RuntimeError("PostgreSQL export failed")
