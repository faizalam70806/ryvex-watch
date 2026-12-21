"""Encrypt a dump from the running private beta without exposing the PostgreSQL port."""

import argparse
import subprocess
import sys
from pathlib import Path

from app.db.archive import OWNER, write_dump
from check_host import docker, inspect, validate_db
from staging import require


def backup(recipient, output):
    db = inspect().get("db")
    require(db, "The beta database container is missing")
    validate_db(db)
    # Pin the container ID verified above and use the internal Unix socket.
    # No shell, pseudo-terminal, password arguments or administrator DB login.
    cmd = ["exec", "--user", "postgres", "-e", "PGHOST=/var/run/postgresql", db["id"]]
    result = docker(
        *cmd,
        "psql",
        "-X",
        "-w",
        "-U",
        OWNER,
        "-d",
        "ryvex",
        "-At",
        "-c",
        "SELECT current_user, current_database(),id FROM public.registry WHERE id='pypi'",
    )
    require(result.strip() == f"{OWNER}|ryvex|pypi", "Expected the Ryvex registry and owner role")
    write_dump("ryvex", recipient, output, prefix=["docker", *cmd])


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--recipient", required=True, help="Native age public recipient")
    parser.add_argument("output", type=Path, help="New .age archive outside the source directory")
    args = parser.parse_args()
    try:
        backup(args.recipient, args.output)
        print("Encrypted database archive written. Test recovery on a separate isolated database.")
    except (ValueError, RuntimeError) as exc:
        sys.exit(str(exc))
    except (KeyError, TypeError, OSError, subprocess.SubprocessError):
        sys.exit("Export failed. Check the destination, age installation and beta Docker context.")
