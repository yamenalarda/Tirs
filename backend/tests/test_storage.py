from __future__ import annotations

import hashlib

import pytest

from app.storage import LocalFilesystemStorage, get_storage_backend


def test_local_storage_round_trip_and_checksum(tmp_path):
    storage = LocalFilesystemStorage(tmp_path)
    data = b"private manuscript media fixture"
    stored = storage.put("institution-1/manuscript-2/page-3.bin", data, "application/octet-stream")
    assert stored.sha256 == hashlib.sha256(data).hexdigest()
    assert stored.byte_size == len(data)
    assert storage.read(stored.object_key) == data


@pytest.mark.parametrize("key", ["../outside", "/absolute/path", "a/../../outside", r"a\\..\\outside"])
def test_storage_rejects_path_traversal(tmp_path, key):
    storage = LocalFilesystemStorage(tmp_path)
    with pytest.raises(ValueError):
        storage.put(key, b"not allowed", "application/octet-stream")


def test_storage_rejects_empty_payload(tmp_path):
    storage = LocalFilesystemStorage(tmp_path)
    with pytest.raises(ValueError, match="non-empty"):
        storage.put("safe/object.bin", b"", "application/octet-stream")


def test_storage_provider_fails_closed_when_not_configured(monkeypatch):
    monkeypatch.setenv("TIRS_STORAGE_BACKEND", "unconfigured-cloud")
    with pytest.raises(RuntimeError, match="not configured"):
        get_storage_backend()


def test_storage_provider_uses_configured_private_local_root(monkeypatch, tmp_path):
    monkeypatch.setenv("TIRS_STORAGE_BACKEND", "local")
    monkeypatch.setenv("TIRS_STORAGE_ROOT", str(tmp_path / "private-media"))
    storage = get_storage_backend()
    assert isinstance(storage, LocalFilesystemStorage)
    assert storage.root == (tmp_path / "private-media").resolve()


def test_local_storage_objects_are_private_on_posix(tmp_path):
    import os
    import stat

    if os.name != "posix":
        pytest.skip("POSIX permission modes are not available")
    storage = LocalFilesystemStorage(tmp_path / "private-root")
    stored = storage.put("private/page.bin", b"private bytes", "application/octet-stream")
    mode = stat.S_IMODE((storage.root / stored.object_key).stat().st_mode)
    assert mode == 0o600
    assert stat.S_IMODE(storage.root.stat().st_mode) == 0o700
