"""Synthetic Docker responses. These tests never contact a Docker daemon."""

import json

import pytest

import check_host as host

ORIGIN = "https://beta.example.org"


def containers():
    common = {
        "project": "ryvex-beta",
        "oneoff": "False",
        "status": "running",
        "restart": "unless-stopped",
        "health": "healthy",
        "exit": 0,
        "image": "sha256:release",
        "user": "10001:10001",
        "privileged": False,
        "readonly": True,
        "drop": ["ALL"],
        "security": ["no-new-privileges=true"],
        "network": "ryvex-beta_default",
        "ports": {},
        "bindings": {},
        "mounts": [],
    }
    web = {"8182/tcp": [{"HostIp": "127.0.0.1", "HostPort": "8182"}]}
    return [
        dict(
            common,
            service="web",
            ports=web,
            bindings=web,
            cmd=[
                "python",
                "-m",
                "uvicorn",
                "app.web.container:beta",
                "--factory",
                "--no-access-log",
                "--no-proxy-headers",
            ],
        ),
        dict(common, service="worker", cmd=["python", "-m", "app.jobs.worker"]),
        dict(
            common,
            service="migrate",
            cmd=["python", "-m", "app.db.migrate", "--web-policies"],
            status="exited",
            restart="no",
            health="",
        ),
        dict(
            common,
            service="db",
            cmd=["postgres"],
            ports={"5432/tcp": None},
            mounts=[
                {
                    "Type": "volume",
                    "Name": "ryvex-beta_pgdata",
                    "Destination": "/var/lib/postgresql/data",
                    "RW": True,
                }
            ],
        ),
    ]


def test_acceptance(monkeypatch):
    rows = {str(i) * 64: row for i, row in enumerate(containers())}
    calls = []

    def docker(*args):
        calls.append(args)
        if args[0] == "ps":
            return "\n".join(rows)
        if args[0] == "inspect":
            assert "Env" not in args[-2] and "Log" not in args[-2]
            row = rows[args[-1]]
            return "\n".join(json.dumps(row[k]) for k in [*host.FIELDS, "health"])
        assert args[0] == "exec" and args[2:5] == ("python", "-m", "app.preflight")
        return json.dumps(
            {
                "origin": ORIGIN,
                "redirect_uri": ORIGIN + "/auth/callback",
                "restricted_role": True,
                "worker_online": True,
                "suspended": False,
            }
        )

    monkeypatch.setattr(host, "docker", docker)
    assert host.check(ORIGIN)["docker_checks"] == "passed"
    assert len(calls) == 8
    with pytest.raises(RuntimeError, match="origin"):
        host.check("https://other.example.org")
    rows["1" * 64]["service"] = "web"
    with pytest.raises(RuntimeError, match="duplicate"):
        host.check(ORIGIN)


@pytest.mark.parametrize(
    "service,field,bad",
    [
        ("migrate", "exit", 1),
        ("migrate", "restart", "always"),
        ("web", "restart", "no"),
        ("worker", "restart", "on-failure"),
        ("db", "restart", "no"),
        ("migrate", "status", "running"),
        ("web", "privileged", True),
        ("web", "ports", {"8182/tcp": [{"HostIp": "0.0.0.0", "HostPort": "8182"}]}),
        ("db", "bindings", {"5432/tcp": [{"HostIp": "127.0.0.1", "HostPort": "5432"}]}),
        ("db", "mounts", []),
        ("worker", "network", "host"),
        ("worker", "readonly", False),
        ("worker", "drop", None),
        ("worker", "image", "old"),
        ("worker", "health", "unhealthy"),
        ("web", "security", []),
        ("web", "mounts", [{"Type": "bind"}]),
        ("web", "cmd", ["pilot"]),
    ],
)
def test_reject_runtime_drift(service, field, bad):
    rows = {row["service"]: row for row in containers()}
    rows[service][field] = bad
    with pytest.raises(RuntimeError):
        host.validate(rows)


@pytest.mark.parametrize(
    "field,bad",
    [
        ("project", "ryvex-local"),
        ("health", "unhealthy"),
        ("ports", {"5432/tcp": [{"HostIp": "0.0.0.0", "HostPort": "5432"}]}),
        (
            "mounts",
            [
                {
                    "Destination": "/var/lib/postgresql/data",
                    "Type": "volume",
                    "Name": "ryvex-local_pgdata",
                    "RW": True,
                }
            ],
        ),
    ],
)
def test_backup_rejects_unexpected_database(monkeypatch, tmp_path, field, bad):
    import backup_container

    db = containers()[-1]
    db[field] = bad
    monkeypatch.setattr(backup_container, "inspect", lambda: {"db": db})
    monkeypatch.setattr(backup_container, "docker", lambda *_: pytest.fail("Invalid target reached"))
    with pytest.raises(RuntimeError):
        backup_container.backup("recipient", tmp_path / "archive.age")


def test_backup_pins_database_id(monkeypatch, tmp_path):
    import backup_container

    db = containers()[-1]
    db["id"] = "c" * 64
    monkeypatch.setattr(backup_container, "inspect", lambda: {"db": db})
    commands = []

    def docker(*args):
        commands.append(args)
        return "ryvex_app|ryvex|pypi\n"

    monkeypatch.setattr(backup_container, "docker", docker)
    result = []
    monkeypatch.setattr(backup_container, "write_dump", lambda *a, prefix: result.append((a, prefix)))
    out = tmp_path / "snapshot.age"
    backup_container.backup("recipient", out)
    args, prefix = result[0]
    assert args == ("ryvex", "recipient", out)
    assert prefix == ["docker", *commands[0][: commands[0].index("psql")]]
    assert prefix[-1] == db["id"] and "PGHOST=/var/run/postgresql" in prefix
    assert "-t" not in prefix and "-i" not in prefix
    monkeypatch.setattr(backup_container, "docker", lambda *_: "wrong|ryvex|pypi")
    with pytest.raises(RuntimeError, match="registry"):
        backup_container.backup("recipient", out)
    assert len(result) == 1


@pytest.mark.parametrize(
    "bad",
    [
        "http://beta.example.org",
        "https://127.0.0.1",
        "https://other:8443",
        "https://beta.example.org/",
        "https://user@beta.example.org",
    ],
)
def test_edge_origin_is_exact(bad):
    with pytest.raises((RuntimeError, ValueError)):
        host.probe_edge(bad, 8443)
