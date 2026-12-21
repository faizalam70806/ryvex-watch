"""Hosted input checks using fake web clients and isolated filesystem state."""

import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

import hosted
from staging import nginx_config

HOST = "beta.example.org"
URI = "https://" + HOST + "/auth/callback"
TEST_SECRET = "private-test-value"


def fake_client(directory, **overrides):
    directory.chmod(0o700)
    data = {
        "client_id": "sample-client.apps.googleusercontent.com",
        "client_secret": TEST_SECRET,
        "redirect_uris": [URI],
        **overrides,
    }
    path = directory / "web.json"
    path.write_text(json.dumps({"web": data}))
    path.chmod(0o600)
    return path


def command(*args):
    return subprocess.run(
        [sys.executable, str(hosted.ROOT / "hosted.py"), *args],
        capture_output=True,
        check=False,
        text=True,
    )


def test_prepare_without_echo_or_overwrite(tmp_path):
    assert URI in command("plan", HOST).stdout
    source = fake_client(tmp_path)
    dest = tmp_path / "beta.env"
    result = command("init", HOST, source, dest)
    assert result.returncode == 0 and URI in result.stdout
    assert dest.stat().st_mode & 0o777 == 0o600
    values = hosted.load(dest)
    assert len(values) == 8 and values["RYVEX_GOOGLE_CLIENT_SECRET"] == TEST_SECRET
    assert len(set(values.values())) == 8
    first = dest.read_bytes()
    again = command("init", HOST, source, dest)
    assert again.returncode != 0 and first == dest.read_bytes()
    for call in [result, again]:
        for k, v in values.items():
            if k != "RYVEX_ORIGIN":
                assert v not in call.stdout + call.stderr
    with pytest.raises(ValueError):
        hosted.validate(values | {"RYVEX_WORKER_PASSWORD": values["RYVEX_WEB_PASSWORD"]})
    with dest.open("a") as f:
        f.write("RYVEX_ORIGIN=https://other.example.org\n")
    with pytest.raises(ValueError):
        hosted.load(dest)


@pytest.mark.parametrize(
    "bad",
    [
        {"client_id": "desktop"},
        {"client_secret": TEST_SECRET + "\nEXTRA=value"},
        {"redirect_uris": [URI + "/"]},
        {"redirect_uris": [URI, "https://extra.example.org/auth/callback"]},
        {"redirect_uris": None},
        {"client_secret": "${HOME}"},
    ],
)
def test_refuse_wrong_google_settings(tmp_path, bad):
    source = fake_client(tmp_path, **bad)
    dest = tmp_path / "beta.env"
    with pytest.raises(ValueError) as failure:
        hosted.initialize(HOST, source, dest)
    assert TEST_SECRET not in str(failure.value) and not dest.exists()


def test_protect_local_files(tmp_path, monkeypatch):
    file = fake_client(tmp_path)
    file.chmod(0o644)
    with pytest.raises(ValueError):
        hosted.read_private(file)
    file.chmod(0o600)
    alias = tmp_path / "link"
    alias.symlink_to(file)
    with pytest.raises(ValueError):
        hosted.read_private(alias)
    with pytest.raises(ValueError):
        hosted.write_new(Path("relative.env"), "never")
    tmp_path.chmod(0o755)
    with pytest.raises(ValueError):
        hosted.read_private(file)
    tmp_path.chmod(0o700)
    (tmp_path / ".git").mkdir()
    (tmp_path / ".git" / "HEAD").write_text("ref: refs/heads/main")
    with pytest.raises(ValueError):
        hosted.read_private(file)


def test_restricted_edge_rendering(tmp_path):
    tmp_path.chmod(0o700)
    cfg = tmp_path / "nginx.conf"
    assert command("edge", HOST, cfg, "--bind", "192.0.2.10").returncode != 0
    assert not cfg.exists()
    call = command("edge", HOST, cfg, "--bind", "192.0.2.10", "--allow", "198.51.100.42")
    assert call.returncode == 0
    text = cfg.read_text()
    assert text.count("listen 192.0.2.10:443 ssl") == 2
    assert text.count("listen 127.0.0.1:443 ssl") == 2
    assert "allow 198.51.100.42;" in text and "deny all;" in text
    assert "__" not in text
    assert "access_log off;" in text and "proxy_buffering off;" in text
    assert "proxy_pass http://127.0.0.1:8182;" in text
    for bad in ["0.0.0.0", "::", "10.0.0.0/8", "127.0.0.1", "224.0.0.1", "bad;", "all", "*"]:
        with pytest.raises(ValueError):
            nginx_config(HOST, 443, bind=bad, testers=["192.0.2.3"])
        with pytest.raises(ValueError):
            nginx_config(HOST, 443, bind="192.0.2.3", testers=[bad])


@pytest.mark.skipif(os.getenv("RYVEX_EDGE_TEST") != "1", reason="requires Docker Compose")
def test_compose_settings_offline(tmp_path, monkeypatch):
    source = fake_client(tmp_path)
    dest = tmp_path / "beta.env"
    hosted.initialize(HOST, source, dest)
    monkeypatch.setenv("RYVEX_GOOGLE_CLIENT_SECRET", "unexpected-host-value")
    result = command("check", dest)
    assert result.returncode == 0 and URI in result.stdout
    assert TEST_SECRET not in result.stdout + result.stderr
    assert "unexpected-host-value" not in result.stdout + result.stderr


def test_deployment_sibling_and_source_distribution(tmp_path, monkeypatch):
    install = tmp_path / "watch"
    install.mkdir(mode=0o700)
    monkeypatch.setattr(hosted, "ROOT", install)
    private = tmp_path / "private"
    private.mkdir(mode=0o700)
    assert hosted.private_path(private / "beta.env") == private / "beta.env"
    with pytest.raises(ValueError, match="checkout"):
        hosted.private_path(install / "beta.env")
    (tmp_path / "pypi-sample.csv").touch()
    with pytest.raises(ValueError, match="checkout"):
        hosted.private_path(private / "beta.env")


def test_rotate_only_the_google_secret(tmp_path):
    source = fake_client(tmp_path)
    active, candidate = tmp_path / "beta.env", tmp_path / "candidate.env"
    hosted.initialize(HOST, source, active)
    original = active.read_bytes()
    current = hosted.load(active)
    replacement = "rehearsal-only-secret"
    fake_client(tmp_path, client_secret=replacement)
    call = command("rotate", active, source, candidate)
    assert call.returncode == 0 and URI in call.stdout
    assert hosted.load(candidate) == current | {"RYVEX_GOOGLE_CLIENT_SECRET": replacement}
    assert candidate.stat().st_mode & 0o777 == 0o600
    first = candidate.read_bytes()
    for path in (active, candidate):
        refusal = command("rotate", active, source, path)
        assert refusal.returncode != 0 and "exists" in refusal.stderr
    assert active.read_bytes() == original and candidate.read_bytes() == first
    for value in [replacement, *current.values()]:
        if value != current["RYVEX_ORIGIN"]:
            assert value not in call.stdout + call.stderr + refusal.stderr


@pytest.mark.parametrize(
    "changes",
    [
        {},
        {
            "client_id": "another-client.apps.googleusercontent.com",
            "client_secret": "changed-synthetic-value",
        },
        {"redirect_uris": [URI + "/"], "client_secret": "changed-synthetic-value"},
        {"client_secret": "short"},
        {"client_secret": "unsafe-value\nPGHOST=test"},
    ],
)
def test_refuse_unsafe_rotations(tmp_path, changes):
    active, candidate = tmp_path / "beta.env", tmp_path / "candidate.env"
    hosted.initialize(HOST, fake_client(tmp_path), active)
    original = active.read_bytes()
    call = command("rotate", active, fake_client(tmp_path, **changes), candidate)
    assert call.returncode != 0 and not candidate.exists() and original == active.read_bytes()
    assert TEST_SECRET not in call.stderr and "changed-synthetic-value" not in call.stderr


def test_duplicate_google_fields_are_rejected(tmp_path):
    source = fake_client(tmp_path)
    source.write_text(
        source.read_text().replace('"web": {', '"web": {"client_secret":"another-value",')
    )
    result = command("init", HOST, source, tmp_path / "test.env")
    assert result.returncode != 0 and "Duplicate" in result.stderr
    assert TEST_SECRET not in result.stderr and "another-value" not in result.stderr
