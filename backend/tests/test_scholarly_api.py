from fastapi.testclient import TestClient

from app import main

client = TestClient(main.app)


def test_list_licenses_uses_database_reader(monkeypatch) -> None:
    expected = [{"id": 1, "license_code": "CATALOG-TERMS", "review_status": "pending"}]
    calls = []

    def fake_fetch_all(query, params=()):
        calls.append((query, params))
        return expected

    monkeypatch.setattr(main, "_fetch_all", fake_fetch_all)

    response = client.get("/api/v1/licenses")

    assert response.status_code == 200
    assert response.json() == expected
    assert "FROM licenses" in calls[0][0]


def test_list_archival_sources(monkeypatch) -> None:
    expected = [{"id": 3, "institution": "Example Archive", "title": "Catalogue record"}]
    monkeypatch.setattr(main, "_fetch_all", lambda query, params=(): expected)

    response = client.get("/api/v1/sources")

    assert response.status_code == 200
    assert response.json() == expected


def test_pages_are_selected_only_from_displayable_view(monkeypatch) -> None:
    calls = []

    def fake_fetch_all(query, params=()):
        calls.append(query)
        return []

    monkeypatch.setattr(main, "_fetch_all", fake_fetch_all)

    response = client.get("/api/v1/manuscript-pages")

    assert response.status_code == 200
    assert response.json() == []
    assert "FROM displayable_manuscript_pages" in calls[0]


def test_single_page_not_found_when_not_displayable(monkeypatch) -> None:
    calls = []

    def fake_fetch_one(query, params=()):
        calls.append((query, params))
        return None

    monkeypatch.setattr(main, "_fetch_one", fake_fetch_one)

    response = client.get("/api/v1/manuscript-pages/42")

    assert response.status_code == 404
    assert response.json() == {"detail": "Manuscript page not found"}
    assert calls[0][1] == (42,)


def test_list_endpoints_apply_bounded_pagination(monkeypatch) -> None:
    calls = []

    def fake_fetch_all(query, params=()):
        calls.append((query, params))
        return []

    monkeypatch.setattr(main, "_fetch_all", fake_fetch_all)

    response = client.get("/api/v1/sources?limit=25&offset=50")

    assert response.status_code == 200
    assert response.json() == []
    assert calls[0][1] == (25, 50)
    assert "LIMIT %s OFFSET %s" in calls[0][0]


def test_list_endpoints_reject_unbounded_page_sizes() -> None:
    response = client.get("/api/v1/licenses?limit=101")

    assert response.status_code == 422


def test_database_configuration_error_is_reported_as_service_unavailable(monkeypatch) -> None:
    monkeypatch.delenv("DATABASE_URL", raising=False)

    response = client.get("/api/v1/licenses")

    assert response.status_code == 503
    assert response.json() == {"detail": "Database is not configured"}
