"""Run the beta entry points as separate processes on a disposable bootstrap DB."""

import os
import shutil
import socket
import subprocess
import sys
import time
from contextlib import contextmanager
from pathlib import Path
from tempfile import TemporaryDirectory
from urllib.parse import urlsplit

import httpx

from app.preflight import check_listener
from staging import ROOT, require


@contextmanager
def running(cmd, **kwargs):
    with subprocess.Popen(cmd, **kwargs) as process:
        try:
            yield process
        finally:
            if process.poll() is None:
                process.terminate()
                try:
                    process.wait(timeout=10)
                except subprocess.TimeoutExpired:
                    process.kill()
                    process.wait()
                    raise
            require(process.returncode in (0, -15), "Process failed during rehearsal")


def rehearse(services, socket_dir):
    # The caller supplies only the temporary cluster created by verify_postgres.py.
    # Mirror the Dockerfile's runtime files without bringing along project state.
    with TemporaryDirectory(prefix="ryvex-image-") as folder, socket.socket() as sock:
        for name in ("app", "migrations", "vendor"):
            shutil.copytree(
                ROOT / name, Path(folder) / name, ignore=shutil.ignore_patterns("__pycache__")
            )
        shutil.copyfile(ROOT / "Kestrel.html", Path(folder) / "Kestrel.html")
        sock.bind(("127.0.0.1", 0))
        port = sock.getsockname()[1]

        def env(name):
            settings = services[name]["environment"].copy()
            settings["RYVEX_DATABASE_URL"] = settings["RYVEX_DATABASE_URL"].replace("@db:5432/", "@/")
            return dict(
                settings, PATH=os.environ["PATH"], PGHOST=socket_dir, PYTHONDONTWRITEBYTECODE="1"
            )

        def command(name):
            cmd = services[name]["command"]
            require(cmd[0] == "python", "Unexpected entrypoint")
            return [sys.executable, *cmd[1:]]

        def probe(name, module, *args, expected=0):
            result = subprocess.run(
                [sys.executable, "-m", module, *args],
                cwd=folder,
                env=env(name),
                timeout=15,
                check=False,
                stdout=subprocess.DEVNULL,
            )
            require(result.returncode == expected, f"Unexpected result for {name} {module} {args}")

        # Migration must be repeatable after a restart. The source queue is empty.
        subprocess.run(command("migrate"), cwd=folder, env=env("migrate"), timeout=30, check=True)
        probe("worker", "app.preflight", "--worker", expected=1)
        web = command("web")
        i = web.index("--host")
        require(web[i : i + 4] == ["--host", "0.0.0.0", "--port", "8182"], "Unexpected web binding")
        web[i : i + 4] = ["--fd", str(sock.fileno())]
        host = urlsplit(env("web")["RYVEX_ORIGIN"]).netloc
        with (
            running(command("worker"), cwd=folder, env=env("worker")) as worker,
            running(web, cwd=folder, env=env("web"), pass_fds=(sock.fileno(),)) as server,
            httpx.Client(
                base_url=f"http://127.0.0.1:{port}", headers={"Host": host}, trust_env=False, timeout=3
            ) as client,
        ):
            deadline = time.monotonic() + 15
            while time.monotonic() < deadline:
                require(worker.poll() is None and server.poll() is None, "Beta process exited")
                try:
                    response = client.get("/health")
                    if response.status_code == 200 and response.json().get("worker") == "Online":
                        break
                except httpx.TransportError:
                    pass
                time.sleep(0.15)
            else:
                raise RuntimeError("Web/worker readiness deadline exceeded")
            require(check_listener(client), "Beta route check failed")
            probe("web", "app.preflight")
            probe("worker", "app.preflight", "--worker")
            probe("worker", "app.ops", "status")
        require(worker.returncode == 0, "Worker failed to stop gracefully")
        print("Beta process boot, health, private routes and shutdown passed", flush=True)
