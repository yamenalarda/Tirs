"""Real PostgreSQL integration tests for license-enforced scholarly access.

Set TIRS_TEST_DATABASE_URL to a disposable PostgreSQL database to enable these tests.
Each test run gets an isolated schema; the database itself is never dropped.
"""
from __future__ import annotations

import os
import uuid
from pathlib import Path

import psycopg
import pytest
from fastapi.testclient import TestClient
from psycopg.conninfo import make_conninfo

from app import main

MIGRATIONS_DIR = Path(__file__).resolve().parents[1] / "migrations"
TEST_DATABASE_URL = os.environ.get("TIRS_TEST_DATABASE_URL")


@pytest.fixture()
def postgres_client(monkeypatch):
    if not TEST_DATABASE_URL:
        pytest.skip("Set TIRS_TEST_DATABASE_URL to run PostgreSQL integration tests")

    schema = f"tirs_test_{uuid.uuid4().hex}"
    with psycopg.connect(TEST_DATABASE_URL, autocommit=True) as admin:
        admin.execute(f'CREATE SCHEMA "{schema}"')

    isolated_url = make_conninfo(
        TEST_DATABASE_URL,
        options=f"-c search_path={schema}",
    )
    try:
        with psycopg.connect(isolated_url) as connection:
            for migration_path in sorted(MIGRATIONS_DIR.glob("*.sql")):
                connection.execute(
                    migration_path.read_text(encoding="utf-8"),
                    prepare=False,
                )

        monkeypatch.setenv("DATABASE_URL", isolated_url)
        yield TestClient(main.app)
    finally:
        with psycopg.connect(TEST_DATABASE_URL, autocommit=True) as admin:
            admin.execute(f'DROP SCHEMA IF EXISTS "{schema}" CASCADE')


def _insert_license(connection_url: str, code: str, *, display: bool, training: bool) -> int:
    with psycopg.connect(connection_url) as connection:
        row = connection.execute(
            """
            INSERT INTO licenses (
                license_code, name, allows_display, allows_training,
                review_status, reviewed_by, reviewed_at
            )
            VALUES (%s, %s, %s, %s, 'verified', 'integration-test',
                    NOW())
            RETURNING id
            """,
            (code, f"Test license {code}", display, training),
        ).fetchone()
        return row[0]


def _insert_page(connection_url: str, license_id: int, label: str) -> int:
    with psycopg.connect(connection_url) as connection:
        source_id = connection.execute(
            """
            INSERT INTO archival_sources (institution, title)
            VALUES ('Integration Test Archive', 'Synthetic catalogue record')
            RETURNING id
            """
        ).fetchone()[0]
        return connection.execute(
            """
            INSERT INTO manuscript_pages (
                source_id, page_label, image_object_key, image_sha256,
                media_type, license_id, record_status
            )
            VALUES (%s, %s, %s, %s, 'image/png', %s, 'published')
            RETURNING id
            """,
            (source_id, label, f"test/{label}.png", "a" * 64, license_id),
        ).fetchone()[0]


def test_api_exposes_only_pages_with_verified_display_permission(postgres_client):
    connection_url = os.environ["DATABASE_URL"]
    allowed_license = _insert_license(
        connection_url, "DISPLAY-YES", display=True, training=False
    )
    denied_license = _insert_license(
        connection_url, "DISPLAY-NO", display=False, training=False
    )
    allowed_page = _insert_page(connection_url, allowed_license, "allowed")
    _insert_page(connection_url, denied_license, "denied")

    response = postgres_client.get("/api/v1/manuscript-pages")

    assert response.status_code == 200
    assert [page["id"] for page in response.json()] == [allowed_page]
    assert "image_object_key" not in response.json()[0]
    assert "image_sha256" not in response.json()[0]


def test_api_returns_404_for_page_without_display_permission(postgres_client):
    connection_url = os.environ["DATABASE_URL"]
    denied_license = _insert_license(
        connection_url, "DETAIL-DENIED", display=False, training=False
    )
    denied_page = _insert_page(connection_url, denied_license, "private")

    response = postgres_client.get(f"/api/v1/manuscript-pages/{denied_page}")

    assert response.status_code == 404


def test_training_view_requires_review_and_expert_approval(postgres_client):
    connection_url = os.environ["DATABASE_URL"]
    license_id = _insert_license(
        connection_url, "TRAINING-YES", display=False, training=True
    )
    page_id = _insert_page(connection_url, license_id, "training")
    with psycopg.connect(connection_url) as connection:
        line_id = connection.execute(
            """
            INSERT INTO page_lines (page_id, line_number, baseline, polygon)
            VALUES (%s, 1, '[[0, 10], [100, 10]]',
                    '[[0, 0], [100, 0], [100, 20], [0, 20]]')
            RETURNING id
            """,
            (page_id,),
        ).fetchone()[0]
        revision_id = connection.execute(
            """
            INSERT INTO transcription_revisions (
                page_line_id, revision_number, text_syriac, origin,
                review_status, created_by
            )
            VALUES (%s, 1, 'ܫܠܡܐ', 'human', 'reviewed', 'integration-test')
            RETURNING id
            """,
            (line_id,),
        ).fetchone()[0]

        before_approval = connection.execute(
            "SELECT revision_id FROM training_eligible_revisions"
        ).fetchall()
        assert before_approval == []

        connection.execute(
            """
            INSERT INTO expert_training_approvals (revision_id, expert_identifier)
            VALUES (%s, 'approved-expert')
            """,
            (revision_id,),
        )
        after_approval = connection.execute(
            "SELECT revision_id FROM training_eligible_revisions"
        ).fetchall()

    assert after_approval == [(revision_id,)]


def test_line_geometry_is_visible_only_for_displayable_pages(postgres_client):
    connection_url = os.environ["DATABASE_URL"]
    allowed_license = _insert_license(
        connection_url, "LINES-DISPLAY-YES", display=True, training=False
    )
    denied_license = _insert_license(
        connection_url, "LINES-DISPLAY-NO", display=False, training=False
    )
    allowed_page = _insert_page(connection_url, allowed_license, "lines-allowed")
    denied_page = _insert_page(connection_url, denied_license, "lines-denied")

    with psycopg.connect(connection_url) as connection:
        for page_id in (allowed_page, denied_page):
            connection.execute(
                """
                INSERT INTO page_lines (page_id, line_number, baseline, polygon)
                VALUES (%s, 1, '[[0, 10], [100, 10]]',
                        '[[0, 0], [100, 0], [100, 20], [0, 20]]')
                """,
                (page_id,),
            )

    allowed_response = postgres_client.get(
        f"/api/v1/manuscript-pages/{allowed_page}/lines"
    )
    denied_response = postgres_client.get(
        f"/api/v1/manuscript-pages/{denied_page}/lines"
    )

    assert allowed_response.status_code == 200
    assert len(allowed_response.json()) == 1
    assert allowed_response.json()[0]["baseline"] == [[0, 10], [100, 10]]
    assert denied_response.status_code == 200
    assert denied_response.json() == []


def test_public_transcriptions_require_review_and_display_permission(postgres_client):
    url = os.environ["DATABASE_URL"]
    display_license = _insert_license(
        url, "TEXT-DISPLAY-YES", display=True, training=False
    )
    hidden_license = _insert_license(
        url, "TEXT-DISPLAY-NO", display=False, training=False
    )
    display_page = _insert_page(url, display_license, "text-public")
    hidden_page = _insert_page(url, hidden_license, "text-hidden")

    with psycopg.connect(url) as connection:
        line_ids = {}
        for page_id in (display_page, hidden_page):
            line_ids[page_id] = connection.execute(
                """
                INSERT INTO page_lines (page_id, line_number, baseline, polygon)
                VALUES (%s, 1, '[[0, 10], [100, 10]]',
                        '[[0, 0], [100, 0], [100, 20], [0, 20]]')
                RETURNING id
                """,
                (page_id,),
            ).fetchone()[0]

        reviewed_id = connection.execute(
            """
            INSERT INTO transcription_revisions
                (page_line_id, revision_number, text_syriac, origin,
                 review_status, created_by)
            VALUES (%s, 1, 'ܫܠܡܐ', 'human', 'reviewed', 'expert')
            RETURNING id
            """,
            (line_ids[display_page],),
        ).fetchone()[0]
        connection.execute(
            """
            INSERT INTO transcription_revisions
                (page_line_id, revision_number, text_syriac, origin,
                 review_status, created_by)
            VALUES (%s, 2, 'ܒܝܬܐ', 'htr', 'unreviewed', 'system')
            """,
            (line_ids[display_page],),
        )
        connection.execute(
            """
            INSERT INTO transcription_revisions
                (page_line_id, revision_number, text_syriac, origin,
                 review_status, created_by)
            VALUES (%s, 1, 'ܡܠܟܐ', 'human', 'reviewed', 'expert')
            """,
            (line_ids[hidden_page],),
        )

    public_response = postgres_client.get(
        f"/api/v1/manuscript-pages/{display_page}/transcriptions"
    )
    hidden_response = postgres_client.get(
        f"/api/v1/manuscript-pages/{hidden_page}/transcriptions"
    )
    assert public_response.status_code == 200
    assert [row["revision_id"] for row in public_response.json()] == [reviewed_id]
    assert hidden_response.status_code == 200
    assert hidden_response.json() == []


def test_dictionary_search_hides_unverified_or_non_displayable_licenses(postgres_client):
    url = os.environ["DATABASE_URL"]
    visible_license = _insert_license(
        url, "DICT-VISIBLE", display=True, training=False
    )
    hidden_license = _insert_license(
        url, "DICT-HIDDEN", display=False, training=False
    )
    with psycopg.connect(url) as connection:
        source_visible = connection.execute(
            """
            INSERT INTO dictionary_sources
                (title, bibliographic_citation, license_id)
            VALUES ('Visible test lexicon', 'Synthetic integration fixture', %s)
            RETURNING id
            """,
            (visible_license,),
        ).fetchone()[0]
        source_hidden = connection.execute(
            """
            INSERT INTO dictionary_sources
                (title, bibliographic_citation, license_id)
            VALUES ('Hidden test lexicon', 'Synthetic integration fixture', %s)
            RETURNING id
            """,
            (hidden_license,),
        ).fetchone()[0]
        connection.execute(
            """
            INSERT INTO dictionary_entries
                (source_id, license_id, lemma, normalized_lemma,
                 language_code, gloss)
            VALUES (%s, %s, 'ܫܠܡܐ', 'ܫܠܡܐ', 'syc', 'synthetic test gloss'),
                   (%s, %s, 'ܫܠܡܐ', 'ܫܠܡܐ', 'syc', 'hidden synthetic gloss')
            """,
            (source_visible, visible_license, source_hidden, hidden_license),
        )

    response = postgres_client.get("/api/v1/dictionary/entries?q=ܫܠܡܐ")
    assert response.status_code == 200
    assert len(response.json()) == 1
    assert response.json()[0]["gloss"] == "synthetic test gloss"


def test_dictionary_entry_is_hidden_when_its_source_license_is_not_displayable(postgres_client):
    url = os.environ["DATABASE_URL"]
    visible_entry_license = _insert_license(
        url, "DICT-ENTRY-YES", display=True, training=False
    )
    hidden_source_license = _insert_license(
        url, "DICT-SOURCE-NO", display=False, training=False
    )
    with psycopg.connect(url) as connection:
        source_id = connection.execute(
            """
            INSERT INTO dictionary_sources
                (title, bibliographic_citation, license_id)
            VALUES ('Restricted source', 'Synthetic test citation', %s)
            RETURNING id
            """,
            (hidden_source_license,),
        ).fetchone()[0]
        connection.execute(
            """
            INSERT INTO dictionary_entries
                (source_id, license_id, lemma, normalized_lemma,
                 language_code, gloss)
            VALUES (%s, %s, 'ܒܝܬܐ', 'ܒܝܬܐ', 'syc', 'must remain hidden')
            """,
            (source_id, visible_entry_license),
        )

    response = postgres_client.get("/api/v1/dictionary/entries?q=ܒܝܬܐ")
    assert response.status_code == 200
    assert response.json() == []


def test_verified_cpa_catalogue_and_open_bibliography_are_seeded(postgres_client):
    url = os.environ["DATABASE_URL"]
    with psycopg.connect(url) as connection:
        catalogue = connection.execute(
            """
            SELECT shelfmark, institution, catalog_uri
            FROM archival_sources
            WHERE shelfmark IN ('Vat. sir. 19', 'Vat. sir. 628',
                                'Sinai Syr. 8', 'Sinai Syr. 243')
            ORDER BY shelfmark
            """
        ).fetchall()
        bibliography = connection.execute(
            """
            SELECT rb.title, rb.doi, l.review_status, l.allows_display,
                   l.allows_training
            FROM research_bibliography AS rb
            JOIN licenses AS l ON l.id = rb.license_id
            WHERE rb.citation_key = 'fiori-nicosia-2026-cpa'
            """
        ).fetchall()

    assert len(catalogue) == 4
    assert {row[0] for row in catalogue} == {
        "Vat. sir. 19", "Vat. sir. 628", "Sinai Syr. 8", "Sinai Syr. 243"
    }
    assert len(bibliography) == 1
    assert bibliography[0][0] == (
        "Christian Palestinian Aramaic. New Perspectives on Language and Texts"
    )
    assert bibliography[0][1] == "10.30687/979-12-5742-018-5"
    assert bibliography[0][2:] == ("verified", True, False)
