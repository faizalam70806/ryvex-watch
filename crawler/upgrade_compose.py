"""Rehearse a populated upgrade of the real beta Compose stack inside a disposable, offline guest.

Refuses to start on a Docker engine that already has containers or volumes, or on a host with
outbound access. Prepare the images, wheels and both source trees first. See docs/UPGRADE.md.
"""

import argparse
import json
import os
import secrets
import socket
import subprocess
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from staging import PASSWORDS, SETTINGS, require
from upgrade_lab import PROBE, check_before, check_corrected, check_ledger, check_upgraded

ORIGIN = "https://beta.example.org"
VOLUME = "ryvex-beta_pgdata"
RECOVERY = "ryvex-recovery-lab"
# The recovery hold deliberately changes these, so they are asserted separately.
HELD = {"identities", "registry"}


def command(args, *, env=None, cwd=None, data=None, fail=False, timeout=180):
    result = subprocess.run(
        [str(a) for a in args],
        env=env,
        cwd=cwd,
        input=data,
        capture_output=True,
        text=True,
        timeout=timeout,
        check=False,
    )
    if (result.returncode != 0) != fail:
        detail = "unexpected success" if fail else (result.stderr or result.stdout)[-2500:]
        raise RuntimeError(f"{' '.join(str(a) for a in args[:9])[:160]}: {detail}")
    return result.stdout


def docker(*args, **kwargs):
    return command(["docker", *args], **kwargs)


def offline():
    for address in (("1.1.1.1", 443), ("8.8.8.8", 53), ("151.101.0.223", 443)):
        try:
            socket.create_connection(address, timeout=2).close()
        except OSError:
            continue
        return False
    return True


def rows(facts, *, held=False):
    return {k: v for k, v in facts["tables"].items() if not (held and k in HELD)}


class Stack:
    """The beta project under one release. Both releases share settings, project and volume."""

    def __init__(self, source, tag, settings):
        self.source, self.tag = source, tag
        base = {k: os.environ[k] for k in ("PATH", "HOME") if k in os.environ}
        self.env = {**base, "COMPOSE_DISABLE_ENV_FILE": "1", "RYVEX_ORIGIN": ORIGIN, **settings}

    def compose(self, *args, **kwargs):
        files = ["-f", "compose.yaml", "-f", "compose.beta.yaml"]
        return command(
            ["docker", "compose", "-p", "ryvex-beta", *files, *args],
            env=self.env,
            cwd=self.source,
            **kwargs,
        )

    def build(self):
        docker(
            *("build", "-q", "--network", "none", "--build-arg", "RYVEX_OFFLINE=1"),
            *("-t", self.tag, "."),
            cwd=self.source,
            timeout=600,
        )

    def select(self):
        docker("tag", self.tag, "ryvex-watch:beta")

    def owner(self, *args, **kwargs):
        return self.compose("run", "--rm", "--no-deps", "-T", "migrate", "python", *args, **kwargs)

    def probe(self, phase, state=None, service=None):
        data = json.dumps(state or {})
        if service:
            out = self.compose("exec", "-T", service, "python", "-c", PROBE, phase, data=data)
        else:
            out = self.owner("-c", PROBE, phase, data=data)
        return json.loads(out)

    def migrate(self, **kwargs):
        return self.owner("-m", "app.db.migrate", "--web-policies", **kwargs)

    def refuse_newer_schema(self):
        """Run this exact image as the migrator, whatever release the shared tag now names."""
        result = subprocess.run(
            [
                *("docker", "run", "--rm", "--pull", "never", "--network", "ryvex-beta_default"),
                *("--read-only", "--tmpfs", "/tmp", "-e", "PGPASSWORD", "-e", "RYVEX_DATABASE_URL"),
                *(self.tag, "python", "-m", "app.db.migrate", "--web-policies"),
            ],
            env={
                **self.env,
                "PGPASSWORD": self.env["RYVEX_DB_PASSWORD"],
                "RYVEX_DATABASE_URL": "postgresql+psycopg://ryvex_app@db:5432/ryvex",
            },
            capture_output=True,
            text=True,
            timeout=60,
            check=False,
        )
        require(
            result.returncode != 0 and "Can't locate revision identified by '009'" in result.stderr,
            f"Expected the old build to refuse schema 009: {result.stderr[-500:]}",
        )

    def correct(self, state, *options, **kwargs):
        args = ("correct", state["response"], "--listing", state["listing"], "--reason", "target")
        return self.owner("-m", "app.pilot", *args, *options, **kwargs)

    def up(self):
        self.compose("up", "--no-build", "--pull", "never", "-d", "--wait", "db", "web", "worker")
        self.accept()

    def accept(self):
        """The project's own acceptance check. It also proves matching images and roles."""
        deadline = time.monotonic() + 90
        while True:
            try:
                return command([sys.executable, "check_host.py", ORIGIN], cwd=self.source, env=self.env)
            except RuntimeError:
                if time.monotonic() > deadline:
                    raise
                time.sleep(2)

    def backup(self, recipient, output):
        command(
            [sys.executable, "backup_container.py", "--recipient", recipient, output],
            cwd=self.source,
            env=self.env,
        )

    def images(self):
        ids = self.compose("images", "-q").split()
        return sorted(set(ids))


def volume_identity():
    return docker("volume", "inspect", VOLUME, "--format", "{{.Name}} {{.CreatedAt}}").strip()


def check_roles(stack, state, expected):
    web = stack.probe("roles", state, "web")
    worker = stack.probe("roles", state, "worker")
    require((web["role"], worker["role"]) == ("ryvex_web", "ryvex_worker"), "Unexpected logins")
    require(web["visible"] == expected, f"Unexpected notice visibility {web['visible']}")


class Recovery:
    """A second PostgreSQL server with its own volume, credentials and network."""

    def __init__(self, source):
        self.passwords = {f"RYVEX_{k}": secrets.token_urlsafe(32) for k in PASSWORDS}
        env = {**os.environ, **self.passwords, "POSTGRES_DB": "ryvex"}
        env["POSTGRES_PASSWORD"] = self.passwords["RYVEX_ADMIN_PASSWORD"]
        names = ("POSTGRES_DB", "POSTGRES_PASSWORD", *(k for k in self.passwords if "ADMIN" not in k))
        mounts = [f"{RECOVERY}:/var/lib/postgresql/data"]
        for i, name in enumerate(("init-pilot.sql", "init-web.sql", "init-worker.sql"), 1):
            mounts.append(f"{source / name}:/docker-entrypoint-initdb.d/{i}0.sql:ro")
        docker("network", "create", "--internal", RECOVERY)
        docker(
            *("run", "-d", "--pull", "never", "--name", RECOVERY, "--network", RECOVERY),
            *(part for name in names for part in ("-e", name)),
            *(part for mount in mounts for part in ("-v", mount)),
            "postgres:16",
            env=env,
        )
        self.address = docker(
            "inspect", RECOVERY, "--format", "{{range .NetworkSettings.Networks}}{{.IPAddress}}{{end}}"
        ).strip()
        for _ in range(60):
            try:
                # TCP only answers after the image finishes its private bootstrap.
                docker("exec", RECOVERY, "pg_isready", "-h", "127.0.0.1", "-d", "ryvex")
                break
            except RuntimeError:
                time.sleep(1)

    def admin(self, sql, database="postgres"):
        psql = ("psql", "-X", "-v", "ON_ERROR_STOP=1", "-U", "postgres", "-d", database)
        return docker("exec", "-i", RECOVERY, *psql, data=sql)

    def tool(self, source, *args, **kwargs):
        env = {
            "PATH": os.environ["PATH"],
            "PGHOST": self.address,
            "PGPASSWORD": self.passwords["RYVEX_DB_PASSWORD"],
        }
        return command([sys.executable, "-m", *args], cwd=source, env=env, **kwargs)

    def restore(self, source, name, identity, archive):
        """Follow docs/RECOVERY.md exactly: isolated target, no runtime CONNECT."""
        self.admin(f"CREATE DATABASE {name};")
        self.admin(
            f"""REVOKE ALL ON DATABASE {name} FROM PUBLIC;
            GRANT CONNECT ON DATABASE {name} TO ryvex_app;
            GRANT USAGE, CREATE ON SCHEMA public TO ryvex_app;
            GRANT USAGE ON SCHEMA public TO ryvex_worker, ryvex_web;""",
            name,
        )
        args = ("app.recovery", "restore", "--database", name, "--identity", identity, archive)
        self.tool(source, *args)
        self.tool(source, *args, fail=True)  # A populated target must be refused.

    def container(self, stack, name, role, *args, data=None, detach=None, fail=False):
        key = {"app": "DB", "web": "WEB", "worker": "WORKER"}[role]
        env = {
            **stack.env,
            "PGPASSWORD": self.passwords[f"RYVEX_{key}_PASSWORD"],
            "RYVEX_DATABASE_URL": f"postgresql+psycopg://ryvex_{role}@{RECOVERY}:5432/{name}",
        }
        names = ["PGPASSWORD", "RYVEX_DATABASE_URL"]
        if role == "web":
            names += ["RYVEX_" + k for k in SETTINGS]
        options = ["--read-only", "--tmpfs", "/tmp", "--cap-drop", "ALL", "--network", RECOVERY]
        options += ["-d", "--name", detach] if detach else ["--rm", "-i"]
        for key in names:
            options += ["-e", key]
        return docker(
            "run", "--pull", "never", *options, stack.tag, *args, env=env, data=data, fail=fail
        )

    def probe(self, stack, name, phase, state=None):
        out = self.container(
            stack, name, "app", "python", "-c", PROBE, phase, data=json.dumps(state or {})
        )
        return json.loads(out)

    def open(self, stack, name, state):
        """Grant access only after review, enable the reviewed people and serve the real beta."""
        self.admin(f"GRANT CONNECT ON DATABASE {name} TO ryvex_web, ryvex_worker;")
        for handle in state["people"]:
            self.container(stack, name, "app", "python", "-m", "app.pilot", "enable", handle)
        fresh = {**state, "tokens": self.probe(stack, name, "mint", state)}
        web = stack.compose("config", "--format", "json")
        launch = json.loads(web)["services"]["web"]["command"]
        site = name.replace("_", "-") + "-web"
        self.container(stack, name, "web", *launch, detach=site)
        for _ in range(60):
            try:
                docker("exec", site, "python", "-m", "app.preflight", "--listener")
                break
            except RuntimeError:
                time.sleep(1)
        return fresh, site

    def view(self, site, state):
        out = docker("exec", "-i", site, "python", "-c", PROBE, "view", data=json.dumps(state))
        return json.loads(out)


POLICIES = ("python", "-m", "app.db.migrate", "--web-policies")


def restore_corrected(recovery, new, work, identity, late, state, earlier, after, say):
    """Restore the corrected backup, honor a later deletion, then serve it to reviewed people."""
    new_source = new.source
    target = "ryvex_restore_corrected"
    recovery.restore(new_source, target, identity, late)
    recovery.container(new, target, "app", *POLICIES)
    restored = recovery.probe(new, target, "snapshot")
    require(rows(restored, held=True) == rows(after, held=True), "Restored records differ")
    require(not restored["credentials"], "A restore must not revive sessions")
    # A person deletes their account after the backup. The restore must not bring them back.
    new.probe("erase", {**state, "erase": "stranger"}, "web")
    for _ in range(45):
        source = new.probe("snapshot")
        if source["tables"]["members"][0] == 3:
            break
        time.sleep(1)
    require(source["tables"]["members"][0] == 3, "The scheduler did not purge the account")
    review, plan = work / "restored.review.json", work / "decided.review.json"
    recovery.tool(new_source, "app.reconcile", "prepare", "--database", target, review)
    data = json.loads(review.read_text())
    gone = state["people"]["stranger"]
    require(gone in data["inventory"]["members"] and not data["inventory"]["copies"], "Bad inventory")
    choose = data["decisions"]
    choose["members"] = {k: "erase" if k == gone else "retain" for k in choose["members"]}
    choose["watches"] = {
        k: "pause" if data["inventory"]["watches"][k][0] == gone else "retain"
        for k in choose["watches"]
    }
    choose["responses"] = dict.fromkeys(choose["responses"], "retain")
    plan.touch(0o600)
    plan.write_text(json.dumps(data))
    apply = ("app.reconcile", "apply", "--database", target, plan, "--confirm")
    shown = json.loads(
        recovery.tool(new_source, "app.reconcile", "preview", "--database", target, plan)
    )
    recovery.tool(new_source, *apply, "wrong", fail=True)
    recovery.tool(new_source, *apply, shown["confirmation"])
    kept = {**state, "people": {k: v for k, v in state["people"].items() if k != "stranger"}}
    denied = recovery.container(new, target, "web", "python", "-m", "app.preflight", fail=True)
    require(not denied.strip(), "A runtime login connected before access was granted")
    fresh, site = recovery.open(new, target, kept)
    check_corrected(recovery.view(site, fresh), state, earlier)
    stale = recovery.view(site, state)
    require(all(r["status"] == 401 for r in stale.values()), "An old session worked after restore")
    check_ledger(recovery.probe(new, target, "ledger", state))
    say("encrypted restore reconciled offline, later deletion honored, corrected inbox served")

    return kept, source


def restore_previous(recovery, old, identity, early, state, before, say):
    """Roll back with the old build and its matching backup. Never downgrade corrected rows."""
    target = "ryvex_restore_rollback"
    recovery.restore(old.source, target, identity, early)
    recovery.container(old, target, "app", *POLICIES)
    returned = recovery.probe(old, target, "snapshot")
    require(
        returned["schema"] == "008" and rows(returned, held=True) == rows(before, held=True),
        "Rollback differs from the state before the upgrade",
    )
    fresh, site = recovery.open(old, target, state)
    check_before(recovery.view(site, fresh), state)
    say("rollback: old build refused 009 and served its own matching backup at 008")


def rehearse(old_source, new_source, work, say):
    require(offline(), "This guest still has outbound access. Disconnect it first.")
    require(
        not docker("ps", "-aq").strip() and not docker("volume", "ls", "-q").strip(),
        "Use a dedicated Docker engine with no containers or volumes.",
    )
    settings = {f"RYVEX_{k}": secrets.token_hex(32) for k in SETTINGS + PASSWORDS if k != "ORIGIN"}
    settings["RYVEX_GOOGLE_CLIENT_ID"] = "synthetic.apps.googleusercontent.com"
    old = Stack(old_source, "ryvex-lab:old", settings)
    new = Stack(new_source, "ryvex-lab:new", settings)
    old.build()
    new.build()
    say("built both releases from locked wheels with networking disabled")
    identity = work / "lab.identity"
    command(["age-keygen", "-o", identity])
    identity.chmod(0o600)
    recipient = command(["age-keygen", "-y", identity]).strip()

    old.select()
    old.compose("up", "--no-build", "--pull", "never", "-d", "--wait", "db")
    old.migrate()
    state = {"now": time.time(), "beta": True}
    state.update(old.probe("seed", state))
    before = old.probe("snapshot")
    require(before["schema"] == "008", "The old release must start at schema 008")
    old.up()
    earlier = check_before(old.probe("view", state, "web"), state)
    require(rows(old.probe("snapshot")) == rows(before), "The running old release changed records")
    volume, prior_images = volume_identity(), old.images()
    say("old stack healthy at 008 with the grouped alert, decision and evidence")

    old.compose("stop", "web", "worker")
    early = work / "before-upgrade.dump.age"
    old.backup(recipient, early)
    new.select()
    new.migrate()
    upgraded = new.probe("snapshot")
    require(upgraded["schema"] == "009", "The new release must reach schema 009")
    require(rows(upgraded) == rows(before), "The upgrade changed existing records")
    new.migrate()
    require(new.probe("snapshot") == upgraded, "Repeating the migration changed the store")
    new.up()
    require(volume_identity() == volume, "The database volume was replaced")
    require(new.images() != prior_images, "The upgraded stack still runs the old image")
    check_upgraded(new.probe("view", state, "web"), state, earlier)
    nobody = {"anonymous": [0, 0], "stranger": [0, 0]}
    one = {"curator": [1, 1], "reader": [1, 1], "muted": [1, 1], **nobody}
    check_roles(new, state, one)
    say(f"same volume upgraded to 009, {len(rows(upgraded))} tables unchanged, sessions still valid")

    preview = json.loads(new.correct(state))
    require(rows(new.probe("snapshot")) == rows(upgraded), "Preview wrote to the store")

    def attempt(_):
        try:
            return json.loads(new.correct(state, "--apply"))
        except RuntimeError as exc:
            require("Expected an open evidence report" in str(exc), f"Unexpected failure: {exc}")
            return None

    with ThreadPoolExecutor(2) as pool:
        won = [r for r in pool.map(attempt, range(2)) if r]
    require(len(won) == 1, "The correction must be applied exactly once")
    require(preview == {**won[0], "applied": False}, "Applied counts differ from the preview")
    after = new.probe("snapshot")
    new.correct(state, "--apply", fail=True)
    require(rows(new.probe("snapshot")) == rows(after), "A refused retry changed the store")
    two = {**one, "reader": [2, 1]}

    def corrected(stack=new, tokens=state):
        check_corrected(stack.probe("view", tokens, "web"), state, earlier)
        check_ledger(stack.probe("ledger", state))
        check_roles(stack, tokens, two)

    corrected()
    say("correction delivered once under concurrent retries, both runtime roles refused the ledger")

    late = work / "corrected.dump.age"
    new.backup(recipient, late)
    new.compose("down")
    new.up()
    require(volume_identity() == volume, "Restart replaced the volume")
    require(rows(new.probe("snapshot")) == rows(after), "Restart changed or duplicated records")
    corrected()
    say("containers recreated on the same volume, no duplicate delivery")

    old.refuse_newer_schema()
    require(rows(new.probe("snapshot")) == rows(after), "The refused old build changed the store")
    recovery = Recovery(new_source)
    # Separate databases on the recovery server, so the two drills can run side by side.
    with ThreadPoolExecutor(2) as pool:
        forward = pool.submit(
            restore_corrected, recovery, new, work, identity, late, state, earlier, after, say
        )
        backward = pool.submit(restore_previous, recovery, old, identity, early, state, before, say)
        backward.result()
        kept, source = forward.result()
    result = {"state": kept, "rows": rows(source), "volume": volume, "settings": settings}
    saved = work / "lab-state.json"
    saved.touch(0o600)
    saved.write_text(json.dumps({**result, "earlier": earlier, "images": new.images()}))


def verify_reboot(new_source, work, say):
    """The guest restarted. Nothing calls Compose up. Docker must bring back the same stack."""
    saved = json.loads((work / "lab-state.json").read_text())
    new = Stack(new_source, "ryvex-lab:new", saved["settings"])
    require(offline(), "This guest has outbound access")
    new.accept()
    require(volume_identity() == saved["volume"], "The volume changed across the reboot")
    require(new.images() == saved["images"], "The images changed across the reboot")
    require(rows(new.probe("snapshot")) == saved["rows"], "Records changed across the reboot")
    state = saved["state"]
    state["tokens"] = {k: v for k, v in state["tokens"].items() if k in state["people"]}
    check_corrected(new.probe("view", state, "web"), state, saved["earlier"])
    say("after a guest reboot the same stack is healthy, with one correction and no new delivery")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("old", type=Path, help="Exported crawler directory of the installed release")
    parser.add_argument("new", type=Path, help="Exported crawler directory of the candidate")
    parser.add_argument("work", type=Path, help="New private directory for lab keys and archives")
    parser.add_argument("--after-reboot", action="store_true", help="Recheck the surviving stack")
    args = parser.parse_args()
    os.umask(0o077)

    started = time.monotonic()

    def say(line):
        print(f"ok {time.monotonic() - started:4.0f}s {line}", flush=True)

    try:
        if args.after_reboot:
            verify_reboot(args.new.resolve(), args.work.resolve(), say)
        else:
            args.work.mkdir(mode=0o700)
            rehearse(args.old.resolve(), args.new.resolve(), args.work.resolve(), say)
        print("Compose upgrade rehearsal passed.")
    except (RuntimeError, OSError, subprocess.TimeoutExpired) as exc:
        sys.exit(f"Compose upgrade rehearsal failed: {exc}")


if __name__ == "__main__":
    main()
