from pathlib import Path
from contextlib import contextmanager
import io

import pytest
from fastapi.testclient import TestClient

from app import main, manuscripts
from app.auth import current_user
from app.storage import BackblazeB2StorageBackend, LocalStorageBackend


def test_local_storage_writes_and_resolves_opaque_object_keys(tmp_path):
    storage = LocalStorageBackend(tmp_path)
    key = storage.put(b"private-image-bytes", ".png")

    assert key.startswith("manuscripts/")
    assert Path(storage.resolve(key)).read_bytes() == b"private-image-bytes"
    assert storage.read(key) == b"private-image-bytes"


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



class FakeB2Client:
    def __init__(self):
        self.objects = {}

    def put_object(self, *, Bucket, Key, Body):
        self.objects[(Bucket, Key)] = bytes(Body)

    def get_object(self, *, Bucket, Key):
        if (Bucket, Key) not in self.objects:
            raise FileNotFoundError(Key)
        return {"Body": io.BytesIO(self.objects[(Bucket, Key)])}

    def delete_object(self, *, Bucket, Key):
        self.objects.pop((Bucket, Key), None)


def test_b2_storage_round_trips_private_objects_and_deletes(monkeypatch):
    monkeypatch.setenv("TIRS_B2_ENDPOINT_URL", "https://s3.eu-central-003.backblazeb2.com")
    monkeypatch.setenv("TIRS_B2_REGION", "eu-central-003")
    monkeypatch.setenv("TIRS_B2_ACCESS_KEY_ID", "access-key")
    monkeypatch.setenv("TIRS_B2_SECRET_ACCESS_KEY", "secret-key")
    monkeypatch.setenv("TIRS_B2_BUCKET", "tirs-private")
    client = FakeR2Client()
    storage = BackblazeB2StorageBackend(client=client)

    key = storage.put(b"b2-manuscript-image", ".png")

    assert storage.backend_name == "b2"
    assert storage.read(key) == b"r2-manuscript-image"
    storage.delete(key)
    assert (storage.bucket, key) not in client.objects


def test_b2_storage_requires_complete_configuration(monkeypatch):
    monkeypatch.setenv("TIRS_R2_ACCOUNT_ID", "account-id")
    monkeypatch.delenv("TIRS_R2_ACCESS_KEY_ID", raising=False)
    monkeypatch.setenv("TIRS_R2_SECRET_ACCESS_KEY", "secret-key")
    monkeypatch.setenv("TIRS_R2_BUCKET", "tirs-private")

    monkeypatch.setenv("TIRS_B2_REGION", "eu-central-003")
    with pytest.raises(RuntimeError, match="B2 storage requires"):
        CloudflareR2StorageBackend()


def test_b2_storage_rejects_traversal_keys(monkeypatch):
    monkeypatch.setenv("TIRS_R2_ACCOUNT_ID", "account-id")
    monkeypatch.setenv("TIRS_R2_ACCESS_KEY_ID", "access-key")
    monkeypatch.setenv("TIRS_R2_SECRET_ACCESS_KEY", "secret-key")
    monkeypatch.setenv("TIRS_R2_BUCKET", "tirs-private")
    storage = CloudflareR2StorageBackend(client=FakeR2Client())

    with pytest.raises(ValueError, match="Invalid object key"):
        storage.read("../../private.txt")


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


def test_download_uses_the_storage_backend_recorded_for_the_page(monkeypatch):
    class FakeConnection:
        def execute(self, query, params):
            class Result:
                @staticmethod
                def fetchone():
                    return {
                        "id": 7,
                        "image_object_key": "manuscripts/page.png",
                        "storage_backend": "b2",
                        "media_type": "image/png",
                        "allows_download": True,
                    }
            return Result()

    @contextmanager
    def fake_connect():
        yield FakeConnection()

    requested_backends = []

    class FakeStorage:
        @staticmethod
        def read(key):
            assert key == "manuscripts/page.png"
            return b"private-b2-image"

    def fake_get_storage_backend(backend_name=None):
        requested_backends.append(backend_name)
        return FakeStorage()

    monkeypatch.setattr(manuscripts, "_connect", fake_connect)
    monkeypatch.setattr(manuscripts, "get_storage_backend", fake_get_storage_backend)

    response = manuscripts.download_manuscript_page_image(7)

    assert requested_backends == ["b2"]
    assert response.body == b"private-r2-image"
    assert response.headers["Cache-Control"] == "private, no-store"
