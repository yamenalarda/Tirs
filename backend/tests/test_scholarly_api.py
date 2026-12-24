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


def test_page_lines_are_scoped_to_displayable_pages(monkeypatch) -> None:
    calls = []

    def fake_fetch_all(query, params=()):
        calls.append((query, params))
        return [{"id": 7, "page_id": 12, "line_number": 1,
                 "baseline": [[0, 10], [100, 10]],
                 "polygon": [[0, 0], [100, 0], [100, 20], [0, 20]]}]

    monkeypatch.setattr(main, "_fetch_all", fake_fetch_all)
    response = client.get("/api/v1/manuscript-pages/12/lines?limit=25&offset=5")

    assert response.status_code == 200
    assert response.json()[0]["id"] == 7
    assert calls[0][1] == (12, 25, 5)
    assert "JOIN displayable_manuscript_pages" in calls[0][0]


def test_page_lines_reject_excessive_page_sizes() -> None:
    response = client.get("/api/v1/manuscript-pages/12/lines?limit=501")
    assert response.status_code == 422


def test_transcriptions_are_limited_to_reviewed_text_and_displayable_pages(monkeypatch) -> None:
    calls = []
    monkeypatch.setattr(
        main, "_fetch_all",
        lambda query, params=(): calls.append((query, params)) or [],
    )
    response = client.get("/api/v1/manuscript-pages/9/transcriptions?limit=20&offset=4")
    assert response.status_code == 200
    assert calls[0][1] == (9, 20, 4)
    assert "JOIN displayable_manuscript_pages" in calls[0][0]
    assert "tr.review_status = 'reviewed'" in calls[0][0]


def test_dictionary_search_requires_verified_display_license(monkeypatch) -> None:
    from app import dictionary

    calls = []

    class FakeResult:
        def fetchall(self):
            return []

    class FakeConnection:
        def __enter__(self):
            return self

        def __exit__(self, exc_type, exc, traceback):
            return False

        def execute(self, query, params=()):
            calls.append((query, params))
            return FakeResult()

    monkeypatch.setattr(dictionary, "_connect", lambda: FakeConnection())
    response = client.get("/api/v1/dictionary/entries?q=ܫܠܡܐ")
    assert response.status_code == 200
    assert calls[0][1] == ("CPA", "%ܫܠܡܐ%", "ܫܠܡܐ", "ܫܠܡܐ%", 25, 0)
    assert "de.entry_status = 'reviewed'" in calls[0][0]
    assert "el.review_status = 'verified'" in calls[0][0]
    assert "el.allows_display = TRUE" in calls[0][0]
    assert "CASE WHEN de.normalized_lemma = %s THEN 0" in calls[0][0]


def test_dictionary_search_validates_query_length() -> None:
    assert client.get("/api/v1/dictionary/entries?q=").status_code == 422
    assert client.get("/api/v1/dictionary/entries?q=" + "x" * 101).status_code == 422


def test_annotations_are_scoped_to_reviewed_displayable_text(monkeypatch) -> None:
    calls = []
    monkeypatch.setattr(
        main, "_fetch_all",
        lambda query, params=(): calls.append((query, params)) or [],
    )
    response = client.get("/api/v1/transcription-revisions/4/annotations")
    assert response.status_code == 200
    assert calls[0][1] == (4, 100, 0)
    assert "JOIN displayable_manuscript_pages" in calls[0][0]
    assert "tr.review_status = 'reviewed'" in calls[0][0]


def test_bibliography_endpoint_returns_only_verified_display_licensed_items(monkeypatch) -> None:
    calls = []
    monkeypatch.setattr(
        main, "_fetch_all",
        lambda query, params=(): calls.append((query, params)) or [],
    )
    response = client.get("/api/v1/bibliography?limit=10&offset=5")
    assert response.status_code == 200
    assert calls[0][1] == (10, 5)
    assert "research_bibliography" in calls[0][0]
    assert "l.review_status = 'verified'" in calls[0][0]
    assert "l.allows_display = TRUE" in calls[0][0]


def test_bibliography_pagination_is_bounded() -> None:
    assert client.get("/api/v1/bibliography?limit=101").status_code == 422


def test_dictionary_search_supports_exact_and_prefix_modes(monkeypatch):
    from app import dictionary

    calls = []

    class FakeResult:
        def fetchall(self):
            return []

    class FakeConnection:
        def __enter__(self):
            return self

        def __exit__(self, exc_type, exc, traceback):
            return False

        def execute(self, query, params=()):
            calls.append((query, params))
            return FakeResult()

    monkeypatch.setattr(dictionary, "_connect", lambda: FakeConnection())
    exact = client.get("/api/v1/dictionary/entries?q= ܫܠܡܐ &match=exact")
    assert exact.status_code == 200
    assert calls[-1][1] == ("CPA", "ܫܠܡܐ", "ܫܠܡܐ", "ܫܠܡܐ%", 25, 0)
    prefix = client.get("/api/v1/dictionary/entries?q=ܫܠ&match=prefix")
    assert prefix.status_code == 200
    assert calls[-1][1] == ("CPA", "ܫܠ%", "ܫܠ", "ܫܠ%", 25, 0)


def test_dictionary_search_rejects_unknown_match_mode():
    assert client.get("/api/v1/dictionary/entries?q=ܫܠ&match=regex").status_code == 422
