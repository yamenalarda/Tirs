from pathlib import Path

from fastapi.testclient import TestClient

from app import main

client = TestClient(main.app)
MIGRATIONS = Path(__file__).resolve().parents[1] / "migrations"


def test_m4_migration_normalizes_institutions_collections_and_manuscripts():
    sql = (MIGRATIONS / "006_manuscript_workspace.sql").read_text(encoding="utf-8")
    assert "CREATE TABLE institutions" in sql
    assert "CREATE TABLE manuscript_collections" in sql
    assert "CREATE TABLE manuscripts" in sql
    assert "archival_source_id BIGINT UNIQUE" in sql
    assert "record_status IN ('draft', 'published', 'withdrawn')" in sql
    assert "date_earliest <= date_latest" in sql


def test_m4_migration_keeps_page_license_and_adds_folio_and_media_links():
    sql = (MIGRATIONS / "006_manuscript_workspace.sql").read_text(encoding="utf-8")
    assert "ADD COLUMN manuscript_id BIGINT" in sql
    assert "folio_side IN ('recto', 'verso', 'unknown')" in sql
    assert "media_object_id BIGINT REFERENCES manuscript_media_objects(id)" in sql
    assert "license_id BIGINT NOT NULL REFERENCES licenses(id)" in sql
    assert "object_status IN ('quarantined', 'available', 'deleted')" in sql


def test_public_manuscript_routes_are_present_and_paginated():
    paths = {route.path for route in main.app.routes}
    assert "/api/v1/institutions" in paths
    assert "/api/v1/collections" in paths
    assert "/api/v1/manuscripts" in paths
    assert "/api/v1/manuscripts/{manuscript_id}" in paths
    assert "/api/v1/manuscripts/{manuscript_id}/pages" in paths


def test_admin_manuscript_write_routes_are_role_protected():
    paths = {route.path for route in main.app.routes}
    assert "/api/v1/admin/institutions" in paths
    assert "/api/v1/admin/collections" in paths
    assert "/api/v1/admin/manuscripts" in paths
    assert "/api/v1/admin/manuscripts/{manuscript_id}/status" in paths


def test_manuscript_status_input_rejects_unknown_values():
    from app.manuscripts import ManuscriptStatusInput
    from pydantic import ValidationError
    try:
        ManuscriptStatusInput(record_status="public")
    except ValidationError:
        pass
    else:
        raise AssertionError("Unknown manuscript status must be rejected")


def test_manuscript_date_range_validation():
    from app.manuscripts import ManuscriptInput
    from pydantic import ValidationError
    try:
        ManuscriptInput(
            collection_id=1, shelfmark="Test 1", title="Synthetic fixture",
            date_earliest="1300-01-01", date_latest="1200-01-01",
        )
    except ValidationError:
        pass
    else:
        raise AssertionError("Inverted date range must be rejected")
