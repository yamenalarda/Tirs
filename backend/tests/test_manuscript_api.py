from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app import main
from app.auth import current_user
from app.storage import LocalStorageBackend


def test_local_storage_writes_and_resolves_opaque_object_keys(tmp_path):
    storage = LocalStorageBackend(tmp_path)
    key = storage.put(b"private-image-bytes", ".png")

    assert key.startswith("manuscripts/")
    assert Path(storage.resolve(key)).read_bytes() == b"private-image-bytes"


def test_local_storage_rejects_path_traversal(tmp_path):
    storage = LocalStorageBackend(tmp_path)
    with pytest.raises(ValueError, match="Invalid object key"):
        storage.resolve("../../etc/passwd")
    with pytest.raises(ValueError, match="Invalid object key"):
        storage.delete("../../etc/passwd")


def test_local_storage_rejects_unapproved_suffix(tmp_path):
    storage = LocalStorageBackend(tmp_path)
    with pytest.raises(ValueError, match="Unsupported image suffix"):
        storage.put(b"not-an-image", ".svg")


def test_manuscript_upload_rejects_svg_even_when_mime_claims_png(monkeypatch, tmp_path):
    monkeypatch.setenv("TIRS_STORAGE_ROOT", str(tmp_path))
    main.app.dependency_overrides[current_user] = lambda: {
        "id": 12, "email": "researcher@example.org",
        "role": "researcher", "account_status": "active",
    }
    try:
        response = TestClient(main.app).post(
            "/api/v1/research/manuscripts/1/pages",
            data={"page_label": "1r", "license_id": "1"},
            files={"file": ("image.svg", b"<svg xmlns='http://www.w3.org/2000/svg'/>", "image/png")},
        )
    finally:
        main.app.dependency_overrides.clear()

    assert response.status_code == 415
    assert response.json()["detail"] == "Unsupported or invalid image format"


def test_manuscript_upload_rejects_oversized_payload(monkeypatch):
    main.app.dependency_overrides[current_user] = lambda: {
        "id": 12, "email": "researcher@example.org",
        "role": "researcher", "account_status": "active",
    }
    try:
        response = TestClient(main.app).post(
            "/api/v1/research/manuscripts/1/pages",
            data={"page_label": "1r", "license_id": "1"},
            files={"file": ("large.png", b"x" * (25 * 1024 * 1024 + 1), "image/png")},
        )
    finally:
        main.app.dependency_overrides.clear()

    assert response.status_code == 413
