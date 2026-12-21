"""Render a private TLS edge and validate Compose without loading deployment secrets."""

import argparse
import json
import os
import re
import secrets
import shutil
import subprocess
import sys
from pathlib import Path
from tempfile import TemporaryDirectory

ROOT = Path(__file__).resolve().parent
SETTINGS = ("ORIGIN", "GOOGLE_CLIENT_ID", "GOOGLE_CLIENT_SECRET", "IDENTITY_KEY")
PASSWORDS = ("ADMIN_PASSWORD", "DB_PASSWORD", "WEB_PASSWORD", "WORKER_PASSWORD")


def nginx_config(host, tls_port=8443, app_port=8182):
    if (
        not re.fullmatch(r"(?:[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?\.)+[a-z]{2,63}", host)
        or len(host) > 253
    ):
        raise ValueError("Supply a lowercase DNS name without a scheme, port or path.")
    if tls_port == app_port or not all(1024 <= port <= 65535 for port in (tls_port, app_port)):
        raise ValueError("Use two distinct unprivileged ports.")
    config = (ROOT / "deploy/staging.nginx.conf").read_text()
    return (
        config.replace("__HOST__", host)
        .replace("__TLS_PORT__", str(tls_port))
        .replace("__APP_PORT__", str(app_port))
    )


def compose_binary():
    if shutil.which("docker-compose"):
        return ["docker-compose"]
    if shutil.which("docker"):
        return ["docker", "compose"]
    raise RuntimeError("Docker Compose v2 is required for configuration checks.")


def require(valid, message):
    if not valid:
        raise RuntimeError(message)


def check_config():
    command = compose_binary()
    with TemporaryDirectory(prefix="ryvex-compose-") as home:
        env = {"PATH": os.environ["PATH"], "HOME": home, "COMPOSE_DISABLE_ENV_FILE": "1"}
        env.update({"RYVEX_" + k: secrets.token_hex(32) for k in SETTINGS + PASSWORDS})
        env["RYVEX_ORIGIN"] = "https://beta.example.org"
        env["RYVEX_GOOGLE_CLIENT_ID"] = "synthetic.apps.googleusercontent.com"

        def load(beta, settings):
            files = ["-f", "compose.yaml"]
            if beta:
                files += ["-f", "compose.beta.yaml"]
            result = subprocess.run(
                [
                    *command,
                    "--env-file",
                    os.devnull,
                    "-p",
                    "ryvex-beta" if beta else "ryvex-local",
                    *files,
                    "config",
                    "--format",
                    "json",
                ],
                env=settings,
                cwd=ROOT,
                capture_output=True,
                check=False,
                timeout=25,
            )
            if result.returncode:
                return None
            return json.loads(result.stdout)

        pilot, merged = load(False, env), load(True, env)
        require(pilot and merged, "Compose v2 could not resolve the project")
        require(
            merged["volumes"]["pgdata"]["name"] != pilot["volumes"]["pgdata"]["name"],
            "Pilot and staging data volumes overlap",
        )
        for d, beta in ((pilot, False), (merged, True)):
            services = d["services"]
            require(set(services) == {"web", "db", "worker", "migrate"}, "Unexpected services")
            for name in ("db", "worker", "migrate"):
                require(not services[name].get("ports"), "Only web may publish a port")
            ports = services["web"]["ports"]
            require(
                len(ports) == 1
                and ports[0]["host_ip"] == "127.0.0.1"
                and str(ports[0]["published"]) == "8182"
                and ports[0]["target"] == 8182,
                "Web port must remain private",
            )
            for name, role, secret in [
                ("web", "web", "WEB_PASSWORD"),
                ("worker", "worker", "WORKER_PASSWORD"),
                ("migrate", "app", "DB_PASSWORD"),
            ]:
                svc = services[name]
                require(
                    svc["image"] == ("ryvex-watch:beta" if beta else "ryvex-watch:pilot"),
                    "Unexpected image tag for " + name,
                )
                expected = {
                    "RYVEX_DATABASE_URL": f"postgresql+psycopg://ryvex_{role}@db:5432/ryvex",
                    "PGPASSWORD": env["RYVEX_" + secret],
                }
                if name == "web" and beta:
                    expected.update({"RYVEX_" + k: env["RYVEX_" + k] for k in SETTINGS})
                require(svc["environment"] == expected, "Unexpected credential mapping for " + name)
                require(svc["read_only"] and "ALL" in svc["cap_drop"], "Runtime isolation missing")
                if name != "migrate":
                    require(
                        svc["depends_on"]["migrate"]["condition"] == "service_completed_successfully",
                        "Runtime services must wait for migrations",
                    )
            require("--web-policies" in services["migrate"]["command"], "Policy provisioning missing")
            require(
                all(k not in services["db"]["environment"] for k in ("RYVEX_" + s for s in SETTINGS)),
                "Database should not receive OIDC settings",
            )
            cmd = services["web"]["command"]
            require(
                ("app.web.container:beta" if beta else "app.web.container:pilot") in cmd
                and "--no-proxy-headers" in cmd
                and "--no-access-log" in cmd,
                "Unexpected web launch mode",
            )
        for key in SETTINGS + PASSWORDS:
            partial = env.copy()
            partial.pop("RYVEX_" + key)
            require(load(True, partial) is None, "Compose did not require RYVEX_" + key)
        return merged


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    commands = cli.add_subparsers(dest="command", required=True)
    commands.add_parser("check")
    render = commands.add_parser("render")
    render.add_argument("host")
    render.add_argument("output", type=Path)
    args = cli.parse_args()
    try:
        if args.command == "check":
            check_config()
            print("Compose configuration verified with temporary values. No containers started.")
        else:
            config = nginx_config(args.host)
            with args.output.open("x", encoding="utf-8") as f:
                f.write(config)
            print(
                "Private Nginx configuration written. Validate certificates before starting the edge."
            )
    except (RuntimeError, ValueError, OSError, subprocess.TimeoutExpired) as exc:
        sys.exit(str(exc))


if __name__ == "__main__":
    main()
