"""A clean release is byte-for-byte consistent with its allowlisted inputs."""

from zipfile import ZipFile

import pytest

import verify_release as release


def fixture(tmp_path, content="[Guide](guide%20file.md#verify)"):
    docs = {"README.md": content, "guide file.md": "# Verify"}
    for name, text in docs.items():
        (tmp_path / name).write_text(text)
    return {"Ryvex-Watch/" + name: tmp_path / name for name in docs}


def test_relative_release_docs(tmp_path):
    files = fixture(tmp_path)
    with ZipFile(tmp_path / "test.zip", "w") as archive:
        for name, path in files.items():
            archive.write(path, name)
        assert release.verify(archive, files) == 1


@pytest.mark.parametrize("defect", ["extra", "changed", "absent", "link", "duplicate"])
def test_release_refuses_drift(tmp_path, defect):
    files = fixture(tmp_path, "[Missing](missing.md)") if defect == "link" else fixture(tmp_path)
    with ZipFile(tmp_path / "test.zip", "w") as archive:
        for name, path in files.items():
            if name.endswith("README.md"):
                if defect == "absent":
                    continue
                if defect == "changed":
                    archive.writestr(name, b"x" * path.stat().st_size)
                    continue
            archive.write(path, name)
        if defect == "extra":
            archive.writestr("Ryvex-Watch/crawler/var/test.db", "synthetic")
        if defect == "duplicate":
            with pytest.warns(UserWarning, match="Duplicate"):
                archive.writestr("Ryvex-Watch/README.md", "other")
        with pytest.raises(ValueError):
            release.verify(archive, files)


def test_release_isolated_from_local_settings(monkeypatch):
    keys = [
        "RYVEX_DATABASE_URL",
        "RYVEX_TEST_DB",
        "RYVEX_TEST_ADMIN_DB",
        "PGHOST",
        "PGPASSWORD",
        "PYTEST_ADDOPTS",
        "ALEMBIC_CONFIG",
    ]
    for key in keys:
        monkeypatch.setenv(key, "ignored-value")
    env = release.clean_environment()
    assert "PATH" in env and not set(keys).intersection(env)


def test_archives_match_across_checkout_times_and_modes(tmp_path, monkeypatch):
    import os

    import bundle

    source = tmp_path / "crawler"
    source.mkdir()
    script, doc = source / "start.sh", source / "README.md"
    script.write_text("echo demo")
    doc.write_text("demo")
    monkeypatch.setattr(bundle, "ROOT", source)
    monkeypatch.setattr(bundle, "sources", lambda: [script, doc])
    first, second = tmp_path / "first.zip", tmp_path / "second.zip"
    bundle.write_bundle(first)
    script.chmod(0o755)
    os.utime(doc, (1000000000, 1000000000))
    bundle.write_bundle(second)
    assert first.read_bytes() == second.read_bytes()
    with ZipFile(first) as archive:
        assert archive.getinfo("Ryvex-Watch/crawler/start.sh").external_attr >> 16 == 0o100755
        assert archive.getinfo("Ryvex-Watch/crawler/README.md").external_attr >> 16 == 0o100644
    with pytest.raises(FileExistsError):
        bundle.write_bundle(first)
