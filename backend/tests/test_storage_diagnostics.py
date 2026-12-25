import io
from urllib.error import HTTPError

from fastapi.testclient import TestClient

from app import main, storage_diagnostics
from app.auth import current_user


class FakeDiagnosticStorage:
    endpoint_url = "https://s3.ca-east-006.backblazeb2.com"
    bucket = "tirs-manuscripts-private"

    def __init__(self):
        self.content = None
        self.deleted = False

    def put(self, content, suffix):
        assert suffix == ".png"
        self.content = bytes(content)
        return "diagnostics/synthetic-test.png"

    def read(self, key):
        assert key == "diagnostics/synthetic-test.png"
        return self.content

    def delete(self, key):
        assert key == "diagnostics/synthetic-test.png"
        self.deleted = True


def _admin():
    return {"id": 1, "email": "admin@example.org", "role": "admin",
            "account_status": "active"}


def test_admin_storage_diagnostic_round_trip_and_private_access(monkeypatch):
    storage = FakeDiagnosticStorage()
    monkeypatch.setenv("TIRS_ENABLE_STORAGE_DIAGNOSTICS", "true")
    monkeypatch.setattr(storage_diagnostics, "get_storage_backend", lambda name: storage)

    def denied(request, timeout):
        assert "tirs-manuscripts-private/diagnostics/synthetic-test.png" in request.full_url
        raise HTTPError(request.full_url, 403, "Forbidden", {}, io.BytesIO(b""))

    monkeypatch.setattr(storage_diagnostics, "urlopen", denied)
    main.app.dependency_overrides[current_user] = _admin
    try:
        response = TestClient(main.app).post("/api/v1/admin/storage/diagnostics")
    finally:
        main.app.dependency_overrides.clear()

    assert response.status_code == 200
    assert response.json() == {
        "status": "passed",
        "checks": {
            "upload": True,
            "read_back_match": True,
            "anonymous_access_denied": True,
            "delete": True,
        },
    }
    assert storage.deleted is True


def test_storage_diagnostic_fails_if_anonymous_read_succeeds(monkeypatch):
    storage = FakeDiagnosticStorage()
    monkeypatch.setenv("TIRS_ENABLE_STORAGE_DIAGNOSTICS", "true")
    monkeypatch.setattr(storage_diagnostics, "get_storage_backend", lambda name: storage)

    class PublicResponse(io.BytesIO):
        status = 200
        def __enter__(self):
            return self
        def __exit__(self, *args):
            self.close()

    monkeypatch.setattr(storage_diagnostics, "urlopen", lambda request, timeout: PublicResponse(b"x"))
    main.app.dependency_overrides[current_user] = _admin
    try:
        response = TestClient(main.app).post("/api/v1/admin/storage/diagnostics")
    finally:
        main.app.dependency_overrides.clear()

    assert response.status_code == 503
    assert storage.deleted is True


def test_storage_diagnostic_is_disabled_by_default(monkeypatch):
    monkeypatch.delenv("TIRS_ENABLE_STORAGE_DIAGNOSTICS", raising=False)
    main.app.dependency_overrides[current_user] = _admin
    try:
        response = TestClient(main.app).post("/api/v1/admin/storage/diagnostics")
    finally:
        main.app.dependency_overrides.clear()
    assert response.status_code == 404


def test_storage_diagnostic_reports_safe_upload_error_code(monkeypatch):
    class ProviderError(Exception):
        response = {
            "Error": {"Code": "AccessDenied", "Message": "must never be returned"},
            "ResponseMetadata": {"HTTPStatusCode": 403},
        }

    class FailingStorage(FakeDiagnosticStorage):
        def put(self, content, suffix):
            raise RuntimeError("Could not write manuscript image to Backblaze B2.") from ProviderError()

    storage = FailingStorage()
    monkeypatch.setenv("TIRS_ENABLE_STORAGE_DIAGNOSTICS", "true")
    monkeypatch.setattr(storage_diagnostics, "get_storage_backend", lambda name: storage)
    main.app.dependency_overrides[current_user] = _admin
    try:
        response = TestClient(main.app).post("/api/v1/admin/storage/diagnostics")
    finally:
        main.app.dependency_overrides.clear()

    assert response.status_code == 503
    detail = response.json()["detail"]
    assert "upload" in detail
    assert "AccessDenied" in detail
    assert "HTTP 403" in detail
    assert "must never be returned" not in detail
    assert storage.deleted is False
