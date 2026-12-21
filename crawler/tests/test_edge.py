"""Loopback-only integration test. No external DNS, Google, PyPI or trust-store changes."""

import os
import socket
import ssl
import subprocess
import threading
import time
from contextlib import contextmanager
from urllib.parse import urlsplit

import httpx
import pytest
import uvicorn
from conftest import result
from test_beta import ORIGIN, SESSION, invitation

from app.domain.accounts import purge_next
from app.domain.catalog import DEFAULT
from app.jobs.worker import claim, finish
from check_host import probe_edge
from staging import nginx_config

HOST = urlsplit(ORIGIN).hostname
LOCAL = "127.0.0.1"


def test_edge_config_is_local():
    config = nginx_config(HOST)
    assert "127.0.0.1:8443" in config and "127.0.0.1:8182" in config
    assert "access_log off;" in config and "proxy_buffering off;" in config
    assert "ssl_reject_handshake on;" in config
    for invalid in ("host", "host:123", "wrong.example/path", "bad.example;", "a.b\n", "-x.example"):
        with pytest.raises(ValueError):
            nginx_config(invalid)
    with pytest.raises(ValueError):
        nginx_config(HOST, 8182, 8182)


class Loopback(httpx.AsyncBaseTransport):
    """Keep the browser URL and SNI intact but route to the private test socket."""

    def __init__(self, port, cert):
        self.port = port
        self.transport = httpx.AsyncHTTPTransport(
            verify=ssl.create_default_context(cafile=cert), trust_env=False
        )

    async def handle_async_request(self, request):
        assert request.url.host == HOST and request.url.scheme == "https"
        routed = httpx.Request(
            request.method,
            request.url.copy_with(host=LOCAL, port=self.port),
            headers=request.headers,
            stream=request.stream,
            extensions={**request.extensions, "sni_hostname": HOST},
        )
        return await self.transport.handle_async_request(routed)

    async def aclose(self):
        await self.transport.aclose()


def wait_ready(ready):
    until = time.monotonic() + 8
    while time.monotonic() < until:
        if ready():
            return
        time.sleep(0.04)
    raise RuntimeError("The private test listener did not start")


@contextmanager
def local_edge(tmp_path, app, listener=None):
    cert = tmp_path / "fullchain.pem"
    key = tmp_path / "privkey.pem"
    subprocess.run(
        [
            "openssl",
            "req",
            "-x509",
            "-newkey",
            "rsa:2048",
            "-sha256",
            "-nodes",
            "-days",
            "1",
            "-subj",
            f"/CN={HOST}",
            "-addext",
            f"subjectAltName=DNS:{HOST}",
            "-keyout",
            str(key),
            "-out",
            str(cert),
        ],
        check=True,
        capture_output=True,
    )
    with socket.socket() as upstream, socket.socket() as probe:
        upstream.bind((LOCAL, 0))
        probe.bind((LOCAL, 0))
        port = probe.getsockname()[1]
        config = nginx_config(HOST, port, upstream.getsockname()[1])
        # nginx -t may bind both sockets. Substitute only loopback addresses and a high port.
        external = nginx_config(HOST, 443, bind="192.0.2.10", testers=["198.51.100.42"])
        external = external.replace("192.0.2.10:443 ", f"127.0.0.2:{port} ").replace(
            "127.0.0.1:443 ", f"127.0.0.1:{port} "
        )
        (tmp_path / "restricted.conf").write_text(external)
        (tmp_path / "nginx.conf").write_text(config)
        command = ["nginx", "-e", "stderr", "-p", str(tmp_path) + "/", "-c", "nginx.conf"]
        subprocess.run([*command[:-1], "restricted.conf", "-t"], check=True)
        subprocess.run([*command, "-t"], check=True)
        seen = []

        async def capture(scope, receive, send):
            if scope["type"] == "http":
                seen.append(
                    {
                        k: v
                        for k, v in scope["headers"]
                        if k in (b"host", b"x-real-ip", b"forwarded") or k.startswith(b"x-forwarded-")
                    }
                )
            await app(scope, receive, send)

        server = uvicorn.Server(
            uvicorn.Config(
                capture,
                access_log=False,
                proxy_headers=False,
                log_level="error",
                ws="none",
                timeout_graceful_shutdown=3,
            )
        )
        thread = threading.Thread(target=server.run, kwargs={"sockets": [upstream]}, daemon=True)
        thread.start()
        try:
            wait_ready(lambda: server.started)
            probe.close()
            proc = subprocess.Popen(
                [*command, "-g", "daemon off; master_process off;"], stderr=subprocess.PIPE
            )
            try:

                def ready():
                    if proc.poll() is not None:
                        raise RuntimeError("Private Nginx failed to start")
                    with socket.socket() as s:
                        return s.connect_ex((LOCAL, port)) == 0

                wait_ready(ready)

                def browser():
                    return httpx.AsyncClient(
                        transport=Loopback(port, cert),
                        base_url=ORIGIN,
                        headers={"Origin": ORIGIN},
                        timeout=5,
                    )

                if listener is not None:
                    listener.update(port=port, cert=cert)
                yield browser, seen
            finally:
                proc.terminate()
                try:
                    _, errors = proc.communicate(timeout=5)
                except subprocess.TimeoutExpired:
                    proc.kill()
                    _, errors = proc.communicate()
                assert b"code=example" not in errors and b"state=" not in errors
        finally:
            server.should_exit = True
            thread.join(6)
            assert not thread.is_alive()


@pytest.mark.skipif(os.getenv("RYVEX_EDGE_TEST") != "1", reason="use verify_postgres.py --staging")
def test_tls_invitation_stream_and_deletion(beta, scheduler, tmp_path):
    import asyncio

    owner, _, google, app = beta
    invite = invitation(owner)
    listener = {}
    with local_edge(tmp_path, app, listener) as (browser, seen):
        # A second loopback peer is outside the allowlist, even when it supplies
        # the address of an allowed peer in an HTTP header.
        with socket.create_connection(
            (LOCAL, listener["port"]), timeout=5, source_address=("127.0.0.2", 0)
        ) as raw:
            tls = ssl.create_default_context(cafile=listener["cert"])
            with tls.wrap_socket(raw, server_hostname=HOST) as connection:
                connection.sendall(
                    f"GET /login HTTP/1.1\r\nHost: {HOST}\r\nX-Forwarded-For: {LOCAL}\r\n"
                    "Connection: close\r\n\r\n".encode()
                )
                with connection.makefile("rb") as reply:
                    assert reply.readline().split()[1] == b"403"
        assert seen == []
        probe_edge(ORIGIN, listener["port"], listener["cert"])
        with pytest.raises(ssl.SSLCertVerificationError):
            probe_edge(ORIGIN, listener["port"])

        async def scenario():
            async with browser() as a, browser() as b:
                forged = {
                    "Forwarded": "for=ignored",
                    "X-Real-IP": "irrelevant",
                    "X-Forwarded-Proto": "http",
                    "X-Forwarded-For": "irrelevant",
                    "X-Forwarded-Host": "other.example",
                }
                landing = await a.get("/login", headers=forged)
                assert landing.status_code == 200 and "Sign in with Google" in landing.text
                assert seen[-1] == {b"host": HOST.encode()}
                assert (
                    await a.get("/health", headers={"Host": "elsewhere.example"})
                ).status_code == 421
                assert (await a.post("/auth/start", content=b"x" * 16385)).status_code == 413
                assert (
                    await a.post("/auth/start", headers={"Origin": "https://other.example"})
                ).status_code == 403
                login = await a.get(await google.begin(a, invite))
                assert login.headers["location"] == "/missions"
                assert SESSION in a.cookies and "strict-transport-security" in login.headers
                assert (await b.get(await google.begin(b))).headers["location"] == "/missions"
                body = {"name": "Private TLS check", "target": DEFAULT, "rules": {"numpy": ""}}
                saved = (await a.post("/v1/missions", json=body)).raise_for_status().json()
                url = "/v1/missions/" + saved["id"] + "/events"
                async with b.stream("GET", url) as stream:
                    assert (
                        stream.status_code == 200
                        and "text/event-stream" in stream.headers["content-type"]
                    )
                    lines = stream.aiter_lines()
                    assert (await anext(lines)).startswith("id: ")
                    now = time.time()
                    assert finish(scheduler, claim(scheduler, now), now, reply=result("1.0.tar.gz"))
                    async for line in lines:
                        if "HTTP 200" in line:
                            break
                    else:
                        pytest.fail("Missing committed fetch event")
                    assert (await a.post("/account/sessions/others")).status_code == 303
                    assert "event: reset" in [line async for line in lines]
                assert (await b.get("/v1/missions")).status_code == 401
                closed = await a.post(
                    "/account/delete", data={"handle": "tester", "understood": "delete"}
                )
                assert "Deletion requested" in closed.text
                assert purge_next(scheduler)
                assert (await a.get("/v1/missions")).status_code == 401
                # The private proxy rejects excess starts before they reach the app.
                for _ in range(8):
                    count = len(seen)
                    if (await b.post("/auth/start", data={"invitation": "invalid"})).status_code == 429:
                        assert len(seen) == count
                        break
                else:
                    pytest.fail("No edge rate limit")

        asyncio.run(asyncio.wait_for(scenario(), timeout=22))


@pytest.mark.skipif(os.getenv("RYVEX_EDGE_TEST") != "1", reason="use verify_postgres.py --staging")
def test_operator_login_rehearsal(beta, tmp_path):
    import json

    from sqlalchemy import select
    from test_beta import CLIENT
    from test_hosted import TEST_SECRET, command, fake_client

    import hosted
    from app.db.models import Credential, Identity, LoginFlow

    owner, _, google, app = beta
    secret_invite = invitation(owner)
    active, wrong = tmp_path / "beta.env", tmp_path / "other.env"
    hosted.initialize(HOST, fake_client(tmp_path, client_id=CLIENT), active)
    hosted.initialize(HOST, fake_client(tmp_path), wrong)
    listener = {}
    with local_edge(tmp_path, app, listener) as (_, seen):
        port = str(listener["port"])
        flags = ["--local-tls", port, "--ca-file", listener["cert"]]
        untrusted = command("rehearse", active, "--local-tls", port)
        assert untrusted.returncode != 0 and "TLS" in untrusted.stderr and not seen
        success = command("rehearse", active, *flags)
        assert success.returncode == 0, success.stderr
        report = json.loads(success.stdout)
        assert report["callback"] == ORIGIN + "/auth/callback"
        assert report["cancellation"] == report["authorization_redirect"] == "passed"
        assert report["google_contacted"] is False
        assert "Google consent and token exchange" in report["still_required"]
        mismatch = command("rehearse", wrong, *flags)
        assert mismatch.returncode != 0 and "client ID differs" in mismatch.stderr
        assert google.exchanges == google.downloads == 0
        for run_output in (success, mismatch, untrusted):
            for sensitive in (
                secret_invite,
                CLIENT,
                TEST_SECRET,
                "state=",
                "nonce=",
                "__Host-",
                "Traceback",
            ):
                assert sensitive not in run_output.stdout + run_output.stderr
    with owner.sessions() as s:
        assert not s.scalars(select(LoginFlow)).all()
        assert s.scalars(select(Identity)).one().subject is None
        assert s.scalars(select(Credential)).one().kind == "invite"
