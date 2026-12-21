"""Encrypted PostgreSQL export and offline restore for the dedicated Ryvex beta."""

import argparse
import os
import re
import subprocess
import tempfile
from pathlib import Path

import psycopg

from app.db.archive import OWNER, write_dump


def validate_database(name, restore=False):
    if not os.getenv("PGHOST"):
        raise ValueError("Set PGHOST explicitly to the intended database server or socket directory")
    pattern = r"ryvex_restore_[a-z0-9_]{1,44}" if restore else r"ryvex(?:_[a-z0-9_]{1,48})?"
    if not re.fullmatch(pattern, name):
        raise ValueError("Use a dedicated ryvex database and a new ryvex_restore_NAME for recovery")


def backup(database, recipient, output):
    validate_database(database)
    with psycopg.connect(dbname=database, user=OWNER, connect_timeout=5) as conn:
        if not conn.execute("SELECT id FROM public.registry WHERE id='pypi'").fetchone():
            empty_registry()
    write_dump(database, recipient, output)


def empty_registry():
    raise ValueError("Missing Ryvex registry")


def check_target(conn):
    valid = conn.execute("""
        SELECT current_user='ryvex_app'
        AND NOT has_database_privilege('ryvex_web', current_database(), 'CONNECT')
        AND NOT has_database_privilege('ryvex_worker', current_database(), 'CONNECT')
        AND NOT EXISTS (SELECT FROM pg_class c JOIN pg_namespace n ON n.oid=c.relnamespace
                        WHERE n.nspname='public')
        AND NOT EXISTS (SELECT FROM pg_proc p JOIN pg_namespace n ON n.oid=p.pronamespace
                        WHERE n.nspname='public')
        AND NOT EXISTS (SELECT FROM pg_stat_activity WHERE datname=current_database()
                         AND pid<>pg_backend_pid())
    """).fetchone()[0]
    if not valid:
        raise RuntimeError(
            "Recovery needs an empty, isolated database with neither runtime login connected or granted CONNECT"
        )


def restore(database, identity, archive):
    validate_database(database, restore=True)
    if identity.stat().st_mode & 0o077:
        raise ValueError("Restrict the age identity file to the operator")
    # age can emit partial plaintext before failure. Authenticate the entire archive
    # in an anonymous temporary file before handing it to PostgreSQL.
    # pg_restore inherits the descriptor. Use an unbuffered file so that
    # rewinding after the magic check resets the offset it actually reads.
    with tempfile.TemporaryFile(buffering=0) as clear, archive.open("rb") as source:
        subprocess.run(
            ["age", "--decrypt", "--identity", str(identity)], stdin=source, stdout=clear, check=True
        )
        clear.seek(0)
        if clear.read(5) != b"PGDMP":
            raise ValueError("Expected a custom PostgreSQL archive")
        clear.seek(0)
        with psycopg.connect(dbname=database, user=OWNER, connect_timeout=5, autocommit=True) as conn:
            check_target(conn)
            subprocess.run(
                [
                    "pg_restore",
                    "-w",
                    "--exit-on-error",
                    "--no-owner",
                    "--no-acl",
                    "--single-transaction",
                    "-U",
                    OWNER,
                    "-d",
                    database,
                ],
                stdin=clear,
                check=True,
            )
            with conn.transaction():
                for statement in (
                    "DELETE FROM public.credentials",
                    "DELETE FROM public.login_flows",
                    "DELETE FROM public.request_windows",
                    "UPDATE public.identities SET disabled=true",
                    "UPDATE public.projects SET lease=NULL,token=NULL",
                ):
                    conn.execute(statement)
                if (
                    conn.execute(
                        "UPDATE public.registry SET stopped=true,heartbeat=0 WHERE id='pypi'"
                    ).rowcount
                    != 1
                ):
                    empty_registry()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="action", required=True)
    export = sub.add_parser("backup")
    export.add_argument("--database", default="ryvex")
    export.add_argument("--recipient", required=True)
    export.add_argument("output", type=Path)
    recover = sub.add_parser("restore")
    recover.add_argument("--database", required=True)
    recover.add_argument("--identity", type=Path, required=True)
    recover.add_argument("archive", type=Path)
    args = parser.parse_args()
    try:
        if args.action == "backup":
            backup(args.database, args.recipient, args.output)
            print("Encrypted archive written. Verify it with an isolated recovery drill.")
        else:
            restore(args.database, args.identity, args.archive)
            print(
                "Offline restore complete. Review deletions, disabled accounts and grants before enabling access."
            )
    except (OSError, RuntimeError, ValueError) as exc:
        parser.error(str(exc))
    except (psycopg.Error, subprocess.SubprocessError):
        parser.error(
            "Recovery command failed. Keep any recovery database offline and inspect its state."
        )


if __name__ == "__main__":
    main()
