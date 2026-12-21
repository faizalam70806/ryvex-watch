"""Exercise pilot roles in a fresh local PostgreSQL cluster, with no external listener."""

import argparse
import os
import secrets
import shutil
import subprocess
import sys
from pathlib import Path
from tempfile import TemporaryDirectory

ROOT = Path(__file__).resolve().parent
ADMIN = "postgresql+psycopg://ryvex_tests@/postgres"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    cases = parser.add_mutually_exclusive_group()
    cases.add_argument(
        "--restore", action="store_true", help="Only run the private backup and restore rehearsal"
    )
    cases.add_argument(
        "--scale",
        action="store_true",
        help="Run the synthetic shared-scheduling workload with timing output",
    )
    cases.add_argument(
        "--staging",
        action="store_true",
        help="Also validate Compose and exercise the private HTTPS edge",
    )
    parser.add_argument(
        "--browser", type=Path, help="Include three isolated Chromium profiles with --staging"
    )
    args = parser.parse_args()
    if args.browser and (
        not args.staging or not args.browser.is_absolute() or not args.browser.is_file()
    ):
        parser.error("Use --staging --browser /absolute/path/to/chromium")
    if os.name != "posix" or os.geteuid() == 0:
        sys.exit("Run as a regular Linux or macOS user.")
    tools = ["initdb", "pg_ctl", "createdb", "psql"]
    if args.staging:
        tools.extend(["nginx", "openssl", "age", "age-keygen"])
        from staging import check_config

        services = check_config()["services"]
        print("Merged Compose check passed", flush=True)
    if not args.scale:
        tools.extend(["pg_dump", "pg_restore"])
    for binary in tools:
        if not shutil.which(binary):
            sys.exit(f"Add the PostgreSQL 16 bin directory to PATH. Missing {binary}.")
    env = {k: v for k, v in os.environ.items() if not k.startswith(("PG", "RYVEX_", "PYTEST_"))}

    if args.staging:
        env["RYVEX_EDGE_TEST"] = "1"
        if args.browser:
            env["RYVEX_TEST_BROWSER"] = str(args.browser)

    def run(*args, **kwargs):
        subprocess.run(args, cwd=ROOT, env=env, check=True, **kwargs)

    with TemporaryDirectory(prefix="ryvex-", dir="/tmp") as tmp:
        env.update(PGHOST=tmp, PGUSER="ryvex_tests", PGDATABASE="postgres")
        data = Path(tmp) / "data"
        run(
            "initdb",
            "-D",
            data,
            "-U",
            "ryvex_tests",
            "--auth-local=trust",
            "--auth-host=reject",
            "--no-locale",
            "-E",
            "UTF8",
            stdout=subprocess.DEVNULL,
        )
        # Exercise real role passwords on the bootstrap database. Per-test databases
        # still use trust on this private socket and are never reachable over TCP.
        hba = data / "pg_hba.conf"
        hba.write_text("local ryvex ryvex_app,ryvex_worker,ryvex_web scram-sha-256\n" + hba.read_text())
        run(
            "pg_ctl",
            "-D",
            data,
            "-l",
            Path(tmp) / "log",
            "-o",
            f"-k {tmp} -c listen_addresses='' -c unix_socket_permissions=0700",
            "-w",
            "start",
        )
        try:
            run("createdb", "ryvex")
            env.update(
                RYVEX_DB_PASSWORD=secrets.token_urlsafe(32),
                RYVEX_WEB_PASSWORD=secrets.token_urlsafe(32),
                RYVEX_WORKER_PASSWORD=secrets.token_urlsafe(32),
            )
            if args.staging:
                # Exercise the exact credentials that the merged configuration maps.
                for key in ("RYVEX_DB_PASSWORD", "RYVEX_WEB_PASSWORD", "RYVEX_WORKER_PASSWORD"):
                    env[key] = services["db"]["environment"][key]
            run(
                "psql",
                "-X",
                "-v",
                "ON_ERROR_STOP=1",
                "-d",
                "ryvex",
                "-f",
                "init-pilot.sql",
                "-f",
                "init-web.sql",
                "-f",
                "init-worker.sql",
            )
            passwords = [env.pop("RYVEX_" + role + "_PASSWORD") for role in ["DB", "WEB", "WORKER"]]
            # Negative control for the disposable socket configuration.
            wrong = subprocess.run(
                ["psql", "-X", "-w", "-U", "ryvex_web", "-d", "ryvex", "-c", "SELECT 1"],
                check=False,
                env={**env, "PGPASSWORD": passwords[0], "LC_ALL": "C"},
                capture_output=True,
            )
            if wrong.returncode == 0 or b"password authentication failed" not in wrong.stderr:
                raise RuntimeError("Password protection check failed on the temporary cluster")
            env["PGPASSWORD"] = passwords[0]
            env["RYVEX_DATABASE_URL"] = "postgresql+psycopg://ryvex_app@/ryvex"
            run(sys.executable, "-m", "app.db.migrate", "--web-policies")
            env["PGPASSWORD"] = passwords[1]
            env["RYVEX_DATABASE_URL"] = "postgresql+psycopg://ryvex_web@/ryvex"
            run(sys.executable, "-c", "from app.web.container import pilot; pilot()")
            env["PGPASSWORD"] = passwords[2]
            env["RYVEX_DATABASE_URL"] = "postgresql+psycopg://ryvex_worker@/ryvex"
            run(
                sys.executable,
                "-c",
                "from app.db.access import verify_worker; from app.db.session import Store; verify_worker(Store(scheduler=True))",
            )
            del env["RYVEX_DATABASE_URL"], env["PGPASSWORD"]
            print("Temporary PostgreSQL role authentication passed", flush=True)
            if args.staging:
                from rehearse import rehearse

                rehearse(services, tmp)
            env.update(RYVEX_TEST_DB=ADMIN, RYVEX_TEST_ADMIN_DB=ADMIN)
            run(
                sys.executable,
                "-m",
                "pytest",
                "-q",
                "--tb=short",
                *(
                    ["-s", "tests/test_scale.py"]
                    if args.scale
                    else ["tests/test_postgres_restore.py"]
                    if args.restore
                    else []
                ),
            )
        finally:
            run("pg_ctl", "-D", data, "-m", "fast", "-w", "stop")


if __name__ == "__main__":
    main()
