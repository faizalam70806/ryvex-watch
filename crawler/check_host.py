"""Read-only acceptance checks for a running Ryvex beta Docker project."""

import argparse
import http.client
import json
import re
import socket
import ssl
import subprocess
import sys
from urllib.parse import urlsplit

from staging import nginx_config, require

PROJECT = "ryvex-beta"
ROLES = {"web", "worker", "db", "migrate"}
# Request only the necessary fields. Never collect Config.Env or health check logs.
FIELDS = {
    "project": 'index .Config.Labels "com.docker.compose.project"',
    "service": 'index .Config.Labels "com.docker.compose.service"',
    "oneoff": 'index .Config.Labels "com.docker.compose.oneoff"',
    "status": ".State.Status",
    "restart": ".HostConfig.RestartPolicy.Name",
    "exit": ".State.ExitCode",
    "image": ".Image",
    "user": ".Config.User",
    "cmd": ".Config.Cmd",
    "privileged": ".HostConfig.Privileged",
    "readonly": ".HostConfig.ReadonlyRootfs",
    "drop": ".HostConfig.CapDrop",
    "security": ".HostConfig.SecurityOpt",
    "network": ".HostConfig.NetworkMode",
    "ports": ".NetworkSettings.Ports",
    "bindings": ".HostConfig.PortBindings",
    "mounts": ".Mounts",
}
FORMAT = "\n".join("{{json (" + value + ")}}" for value in FIELDS.values()) + (
    '\n{{if .State.Health}}{{json .State.Health.Status}}{{else}}""{{end}}'
)


def docker(*args):
    result = subprocess.run(["docker", *args], capture_output=True, timeout=25, check=False)
    if result.returncode:
        raise RuntimeError("Docker command failed. Check the selected context and service health.")
    return result.stdout.decode("utf-8")


def inspect():
    ids = docker("ps", "-aq", "--no-trunc", "--filter", f"label=com.docker.compose.project={PROJECT}")
    services = {}
    for key in ids.splitlines():
        require(re.fullmatch("[a-f0-9]{64}", key), "Unexpected container ID")
        lines = docker("inspect", "--type", "container", "--format", FORMAT, key).splitlines()
        record = dict(zip([*FIELDS, "health"], map(json.loads, lines), strict=True))
        name = record["service"]
        require(record["project"] == PROJECT, "Wrong Compose project")
        require(str(record["oneoff"]).lower() == "false", "Finish one-off tasks first")
        require(name in ROLES and name not in services, "Unknown or duplicate service")
        services[name] = dict(record, id=key)
    return services


def validate_db(row):
    """The owner can export a healthy database even if the app is stopped."""
    require(
        row["project"] == PROJECT
        and row["service"] == "db"
        and row["status"] == "running"
        and row["health"] == "healthy"
        and not row["privileged"]
        and row["network"] == PROJECT + "_default",
        "Expected the healthy beta database",
    )
    require(
        not any(value for field in ("ports", "bindings") for value in (row[field] or {}).values()),
        "The beta database must have no published port",
    )
    data = [m for m in row["mounts"] if m["Destination"] == "/var/lib/postgresql/data"]
    require(
        len(data) == 1
        and data[0]["Type"] == "volume"
        and data[0]["Name"] == PROJECT + "_pgdata"
        and data[0]["RW"],
        "Unexpected database volume",
    )


def validate(services):
    require(set(services) == ROLES, "Expected one database, migrator, worker and web container")
    for name, row in services.items():
        require(
            not row["privileged"] and row["network"] == PROJECT + "_default",
            f"{name} must use the private project network without privileged mode",
        )
        expected = {"8182/tcp": [{"HostIp": "127.0.0.1", "HostPort": "8182"}]} if name == "web" else {}
        for field in ("ports", "bindings"):
            actual = {k: v for k, v in (row[field] or {}).items() if v is not None}
            require(actual == expected, f"Unexpected {field} on {name}")
        expected_restart = "no" if name == "migrate" else "unless-stopped"
        require(row["restart"] == expected_restart, f"Unexpected restart policy for {name}")
        if name == "migrate":
            require(row["status"] == "exited" and row["exit"] == 0, "Migration incomplete")
        else:
            require(
                row["status"] == "running" and row["health"] == "healthy", f"Waiting for healthy {name}"
            )
        if name == "db":
            validate_db(row)
            continue
        require(
            row["image"] == services["migrate"]["image"]
            and row["readonly"]
            and row["user"] == "10001:10001"
            and "ALL" in (row["drop"] or [])
            and any(
                opt in ("no-new-privileges", "no-new-privileges:true", "no-new-privileges=true")
                for opt in (row["security"] or [])
            ),
            f"Unexpected {name} image or permissions",
        )
        require(
            all(m["Type"] == "tmpfs" and m["Destination"] == "/tmp" for m in row["mounts"]),
            f"Unexpected mount on {name}",
        )
    require(
        services["worker"]["cmd"] == ["python", "-m", "app.jobs.worker"]
        and services["migrate"]["cmd"] == ["python", "-m", "app.db.migrate", "--web-policies"],
        "Unexpected scheduler or migration command",
    )
    web = services["web"]["cmd"]
    require(
        web[:5] == ["python", "-m", "uvicorn", "app.web.container:beta", "--factory"]
        and "--no-access-log" in web
        and "--no-proxy-headers" in web,
        "Expected the beta web factory",
    )


def loopback_requester(origin, port, ca_file=None):
    """Pin every connection to loopback and verify the intended SNI. Never follow redirects."""
    hostname = urlsplit(origin).hostname
    require(hostname and origin == "https://" + hostname, "Supply the exact HTTPS origin")
    nginx_config(hostname, tls_port=port)
    context = ssl.create_default_context(cafile=ca_file)

    def request(path, host=hostname, *, method="GET", headers=None, data=None):
        require(path.startswith("/") and not path.startswith("//"), "Expected a local path")
        # SNI and Host are independent. The connection always stays on loopback.
        with (
            socket.create_connection(("127.0.0.1", port), timeout=5) as raw,
            context.wrap_socket(raw, server_hostname=hostname) as sock,
        ):
            conn = http.client.HTTPConnection(hostname, timeout=5)
            conn.auto_open = 0
            conn.sock = sock
            try:
                fields = {**(headers or {}), "Host": host, "Connection": "close"}
                conn.request(method, path, body=data, headers=fields)
                with conn.getresponse() as response:
                    body = response.read(65537)
                    require(len(body) <= 65536, "Unexpected edge response size")
                    return response.status, response.headers, body
            finally:
                conn.close()

    return request


def probe_edge(origin, port, ca_file=None):
    """Verify the private ingress without resolving or contacting an external host."""
    get = loopback_requester(origin, port, ca_file)
    status, _, body = get("/health")
    require(status == 200 and json.loads(body).get("database") == "online", "TLS health check failed")
    status, headers, body = get("/login")
    require(
        status == 200
        and b'action="/auth/start"' in body
        and headers.get("Referrer-Policy") == "same-origin"
        and "no-store" in headers.get("Cache-Control", "")
        and "max-age=" in headers.get("Strict-Transport-Security", "")
        and "https://accounts.google.com" in headers.get("Content-Security-Policy", ""),
        "Expected the protected beta login page through TLS",
    )
    status, headers, _ = get("/missions")
    require(
        status == 303 and headers.get("Location") == "/login",
        "Private route exposed or redirected incorrectly",
    )
    require(get("/health", "invalid")[0] == 421, "Edge accepted an unexpected Host")


def check(origin):
    host = urlsplit(origin).hostname
    require(host and origin == "https://" + host, "Supply the exact HTTPS origin")
    nginx_config(host)
    services = inspect()
    validate(services)

    def probe(service, *options):
        return docker("exec", services[service]["id"], "python", "-m", "app.preflight", *options)

    probe("worker", "--worker")
    probe("web", "--listener")
    info = json.loads(probe("web"))
    require(
        info["restricted_role"]
        and info["worker_online"]
        and not info["suspended"]
        and info["origin"] == origin
        and info["redirect_uri"] == origin + "/auth/callback",
        "Unexpected beta origin, role or scheduler state",
    )
    return {
        "project": PROJECT,
        "callback": info["redirect_uri"],
        "docker_checks": "passed",
        "still_required": ["external TLS", "Google consent", "off-host recovery", "pilot workflow"],
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("origin")
    parser.add_argument(
        "--local-tls", type=int, metavar="PORT", help="Also check the local Nginx TLS listener"
    )
    parser.add_argument("--ca-file", help="Trusted CA bundle for the local listener")
    args = parser.parse_args()
    if args.ca_file and args.local_tls is None:
        parser.error("Use --ca-file with --local-tls")
    try:
        report = check(args.origin)
        if args.local_tls is not None:
            try:
                probe_edge(args.origin, args.local_tls, args.ca_file)
            except (OSError, ValueError, http.client.HTTPException) as exc:
                raise RuntimeError(
                    "Local TLS probe failed. Check the hostname, certificate, listener and proxy."
                ) from exc
            report["loopback_tls"] = "passed"
        print(json.dumps(report, indent=2))
    except RuntimeError as exc:
        sys.exit(str(exc))
    except (KeyError, ValueError, TypeError, OSError, subprocess.SubprocessError):
        sys.exit("Docker unavailable or unexpected response. Check the beta host and Docker context.")
