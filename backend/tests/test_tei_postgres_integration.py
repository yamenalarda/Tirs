"""PostgreSQL-backed integration tests for the TEI P5 export endpoint."""
from __future__ import annotations

import os
import uuid
import xml.etree.ElementTree as ET
from pathlib import Path

import psycopg
import pytest
from fastapi.testclient import TestClient
from psycopg.conninfo import make_conninfo
from psycopg.rows import dict_row

from app import main
from app.tei_export import TEI_NS

MIGRATIONS_DIR = Path(__file__).resolve().parents[1] / "migrations"
TEST_DATABASE_URL = os.environ.get("TIRS_TEST_DATABASE_URL")


@pytest.fixture()
def tei_postgres_client(monkeypatch):
    if not TEST_DATABASE_URL:
        pytest.skip("Set TIRS_TEST_DATABASE_URL to run PostgreSQL integration tests")
    schema = f"tirs_tei_test_{uuid.uuid4().hex}"
    with psycopg.connect(TEST_DATABASE_URL, autocommit=True) as admin:
        admin.execute(f'CREATE SCHEMA "{schema}"')
    isolated_url = make_conninfo(TEST_DATABASE_URL, options=f"-c search_path={schema}")
    try:
        with psycopg.connect(isolated_url) as connection:
            for migration_path in sorted(MIGRATIONS_DIR.glob("*.sql")):
                connection.execute(migration_path.read_text(encoding="utf-8"), prepare=False)
        monkeypatch.setenv("DATABASE_URL", isolated_url)
        yield TestClient(main.app)
    finally:
        with psycopg.connect(TEST_DATABASE_URL, autocommit=True) as admin:
            admin.execute(f'DROP SCHEMA IF EXISTS "{schema}" CASCADE')


def test_tei_endpoint_exports_postgres_rows_and_filters_hidden_data(tei_postgres_client):
    url = os.environ["DATABASE_URL"]
    with psycopg.connect(url) as connection:
        user_id = connection.execute(
            """INSERT INTO users
               (email, password_hash, role, account_status, email_verified_at)
               VALUES ('tei-export-fixture@tirs.example.org', 'not-used',
                       'admin', 'active', NOW()) RETURNING id"""
        ).fetchone()[0]
        institution_id = connection.execute(
            "INSERT INTO archival_institutions (name) VALUES ('Synthetic TEI Archive') RETURNING id"
        ).fetchone()[0]
        repository_id = connection.execute(
            """INSERT INTO archival_repositories (institution_id, name)
               VALUES (%s, 'Synthetic Repository') RETURNING id""", (institution_id,)
        ).fetchone()[0]
        collection_id = connection.execute(
            """INSERT INTO archival_collections (repository_id, name)
               VALUES (%s, 'Synthetic CPA Collection') RETURNING id""", (repository_id,)
        ).fetchone()[0]
        manuscript_id = connection.execute(
            """INSERT INTO manuscripts
               (collection_id, shelfmark, title, language_codes, date_display,
                description, record_status, created_by, updated_by)
               VALUES (%s, 'SYN-TEI-001', 'Synthetic Syriac Witness', ARRAY['arc'],
                       '18th century', 'Synthetic integration fixture', 'published',
                       %s, %s) RETURNING id""",
            (collection_id, user_id, user_id),
        ).fetchone()[0]

        def license_row(code: str, display: bool) -> int:
            return connection.execute(
                """INSERT INTO licenses
                   (license_code, name, allows_display, review_status, reviewed_by, reviewed_at)
                   VALUES (%s, %s, %s, 'verified', 'integration-test', NOW())
                   RETURNING id""", (code, f"Synthetic {code}", display)
            ).fetchone()[0]

        visible_license = license_row("TEI-VISIBLE-PAGE", True)
        hidden_page_license = license_row("TEI-HIDDEN-PAGE", False)
        hidden_text_license = license_row("TEI-HIDDEN-TEXT", False)

        def page_row(label: str, sequence: int, license_id: int) -> int:
            source_id = connection.execute(
                """INSERT INTO archival_sources (institution, title)
                   VALUES ('Synthetic TEI Archive', %s) RETURNING id""",
                (f"Synthetic source {label}",),
            ).fetchone()[0]
            return connection.execute(
                """INSERT INTO manuscript_pages
                   (source_id, manuscript_id, page_label, folio_label, sequence_number,
                    image_object_key, image_sha256, media_type, license_id, record_status)
                   VALUES (%s, %s, %s, %s, %s, %s, %s, 'image/png', %s, 'published')
                   RETURNING id""",
                (source_id, manuscript_id, label, label, sequence,
                 f"private/{label}.png", "a" * 64, license_id),
            ).fetchone()[0]

        visible_page = page_row("1r", 1, visible_license)
        hidden_page = page_row("1v", 2, hidden_page_license)

        def line_row(page_id: int) -> int:
            return connection.execute(
                """INSERT INTO page_lines (page_id, line_number, baseline, polygon)
                   VALUES (%s, 1, '[[0, 10], [100, 10]]',
                           '[[0, 0], [100, 0], [100, 20], [0, 20]]')
                   RETURNING id""", (page_id,)
            ).fetchone()[0]

        visible_line = line_row(visible_page)
        hidden_line = line_row(hidden_page)
        visible_revision = connection.execute(
            """INSERT INTO transcription_revisions
               (page_line_id, revision_number, text_syriac, transliteration_latn,
                transliteration_ar, origin, review_status, created_by, transcription_license_id)
               VALUES (%s, 1, 'ܫܠܡܐ ܥܡܟ', 'šlāmā ʿammāḵ', 'سلام معك',
                       'human', 'reviewed', 'integration-test', %s) RETURNING id""",
            (visible_line, visible_license),
        ).fetchone()[0]
        connection.execute(
            """INSERT INTO transcription_revisions
               (page_line_id, revision_number, text_syriac, origin, review_status,
                created_by, transcription_license_id)
               VALUES (%s, 2, 'ܡܠܟܐ-DO-NOT-EXPORT', 'human', 'reviewed',
                       'integration-test', %s)""", (visible_line, hidden_text_license)
        )
        connection.execute(
            """INSERT INTO transcription_revisions
               (page_line_id, revision_number, text_syriac, origin, review_status,
                created_by, transcription_license_id)
               VALUES (%s, 1, 'ܒܝܬܐ-DO-NOT-EXPORT', 'human', 'reviewed',
                       'integration-test', %s)""", (hidden_line, visible_license)
        )
        connection.execute(
            """INSERT INTO transcription_annotations
               (revision_id, start_offset, end_offset, segment_text, reading_status, note)
               VALUES (%s, 0, 4, 'ܫܠܡܐ', 'uncertain', 'Synthetic uncertain reading')""",
            (visible_revision,),
        )

    response = tei_postgres_client.get(f"/api/v1/manuscripts/{manuscript_id}/tei")
    assert response.status_code == 200
    assert response.headers["content-type"].startswith("application/tei+xml")
    assert f'tirs-manuscript-{manuscript_id}.tei.xml' in response.headers["content-disposition"]
    root = ET.fromstring(response.content)
    ns = {"tei": TEI_NS}
    assert root.find(".//tei:msIdentifier/tei:idno", ns).text == "SYN-TEI-001"
    assert root.find(".//tei:ab", ns).text == "ܫܠܡܐ ܥܡܟ"
    assert root.find(".//tei:note[@subtype='latin']", ns).text == "šlāmā ʿammāḵ"
    assert root.find(".//tei:note[@subtype='arabic']", ns).text == "سلام معك"
    assert root.find(".//tei:span[@ana='#reading-status-uncertain']/tei:desc", ns).text == "ܫܠܡܐ"
    assert "ܡܠܟܐ-DO-NOT-EXPORT" not in response.text
    assert "ܒܝܬܐ-DO-NOT-EXPORT" not in response.text
    assert "private/1r.png" not in response.text
    assert [node.attrib["n"] for node in root.findall(".//tei:div[@type='page']", ns)] == ["1r"]
    assert [child.tag.rsplit("}", 1)[-1] for child in root] == [
        "teiHeader", "facsimile", "text", "standOff"
    ]



def test_m10_approval_events_are_append_only_and_revoke_eligibility(tei_postgres_client):
    url = os.environ["DATABASE_URL"]
    with psycopg.connect(url, row_factory=dict_row) as connection:
        reviewer_id = connection.execute(
            """INSERT INTO users
               (email, password_hash, role, account_status, email_verified_at)
               VALUES ('m10-reviewer@tirs.example.org', 'not-used', 'expert', 'active', NOW())
               RETURNING id"""
        ).fetchone()["id"]
        approver_id = connection.execute(
            """INSERT INTO users
               (email, password_hash, role, account_status, email_verified_at)
               VALUES ('m10-approver@tirs.example.org', 'not-used', 'expert', 'active', NOW())
               RETURNING id"""
        ).fetchone()["id"]
        page_license = connection.execute(
            """INSERT INTO licenses
               (license_code, name, allows_training, review_status, reviewed_by, reviewed_at)
               VALUES ('M10-PAGE-TRAIN', 'Synthetic page training', TRUE,
                       'verified', 'integration-test', NOW()) RETURNING id"""
        ).fetchone()["id"]
        text_license = connection.execute(
            """INSERT INTO licenses
               (license_code, name, allows_training, review_status, reviewed_by, reviewed_at)
               VALUES ('M10-TEXT-TRAIN', 'Synthetic text training', TRUE,
                       'verified', 'integration-test', NOW()) RETURNING id"""
        ).fetchone()["id"]
        source_id = connection.execute(
            """INSERT INTO archival_sources (institution, title)
               VALUES ('Synthetic M10 Archive', 'Synthetic approval witness') RETURNING id"""
        ).fetchone()["id"]
        page_id = connection.execute(
            """INSERT INTO manuscript_pages
               (source_id, page_label, image_object_key, image_sha256, media_type,
                license_id, record_status)
               VALUES (%s, 'M10-1r', 'private/m10-synthetic.png', %s,
                       'image/png', %s, 'published') RETURNING id""",
            (source_id, "b" * 64, page_license),
        ).fetchone()["id"]
        line_id = connection.execute(
            """INSERT INTO page_lines
               (page_id, line_number, baseline, polygon, review_status, reviewed_by, reviewed_at)
               VALUES (%s, 1, '[[0, 10], [100, 10]]',
                       '[[0, 0], [100, 0], [100, 20], [0, 20]]',
                       'reviewed', %s, NOW()) RETURNING id""",
            (page_id, reviewer_id),
        ).fetchone()["id"]
        revision_id = connection.execute(
            """INSERT INTO transcription_revisions
               (page_line_id, revision_number, text_syriac, origin, review_status,
                created_by, reviewed_by, reviewed_at, transcription_license_id)
               VALUES (%s, 1, 'ܫܠܡܐ', 'human', 'reviewed',
                       'synthetic-author', %s, NOW(), %s) RETURNING id""",
            (line_id, reviewer_id, text_license),
        ).fetchone()["id"]
        digest = "c" * 64
        approval_id = connection.execute(
            """INSERT INTO expert_training_approvals
               (revision_id, expert_identifier, approval_note, approved_by_user_id,
                approval_status, approval_snapshot_sha256)
               VALUES (%s, 'synthetic-expert', 'Synthetic independent approval',
                       %s, 'active', %s) RETURNING id""",
            (revision_id, approver_id, digest),
        ).fetchone()["id"]

        eligible = connection.execute(
            "SELECT approval_event_id FROM training_eligible_revisions WHERE revision_id = %s",
            (revision_id,),
        ).fetchone()
        assert eligible is not None
        first_event_id = eligible["approval_event_id"]

        first_export_id = connection.execute(
            """INSERT INTO htr_dataset_exports
               (dataset_name, dataset_version, created_by, item_count)
               VALUES ('m10-synthetic-first', '1', %s, 1) RETURNING id""",
            (approver_id,),
        ).fetchone()["id"]
        connection.execute(
            """INSERT INTO htr_dataset_export_items
               (export_id, revision_id, training_approval_id,
                training_approval_event_id, approval_snapshot_sha256,
                page_id, license_id, transcription_license_id, image_sha256, split)
               VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, 'train')""",
            (first_export_id, revision_id, approval_id, first_event_id, digest,
             page_id, page_license, text_license, "b" * 64),
        )

        # A re-approval is a new event and cannot reactivate a snapshot tied to the old event.
        connection.execute(
            """UPDATE expert_training_approvals
               SET approval_status = 'revoked', revoked_at = NOW()
               WHERE id = %s""",
            (approval_id,),
        )
        assert connection.execute(
            "SELECT status FROM htr_dataset_exports WHERE id = %s", (first_export_id,)
        ).fetchone()["status"] == "revoked"
        connection.execute(
            """UPDATE expert_training_approvals
               SET approval_status = 'active', revoked_at = NULL, approved_at = NOW(),
                   approval_note = 'Synthetic independent re-approval'
               WHERE id = %s""",
            (approval_id,),
        )
        latest = connection.execute(
            "SELECT approval_event_id FROM training_eligible_revisions WHERE revision_id = %s",
            (revision_id,),
        ).fetchone()
        assert latest is not None and latest["approval_event_id"] != first_event_id
        assert connection.execute(
            "SELECT status FROM htr_dataset_exports WHERE id = %s", (first_export_id,)
        ).fetchone()["status"] == "revoked"

        second_export_id = connection.execute(
            """INSERT INTO htr_dataset_exports
               (dataset_name, dataset_version, created_by, item_count)
               VALUES ('m10-synthetic-second', '1', %s, 1) RETURNING id""",
            (approver_id,),
        ).fetchone()["id"]
        connection.execute(
            """INSERT INTO htr_dataset_export_items
               (export_id, revision_id, training_approval_id,
                training_approval_event_id, approval_snapshot_sha256,
                page_id, license_id, transcription_license_id, image_sha256, split)
               VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, 'train')""",
            (second_export_id, revision_id, approval_id, latest["approval_event_id"], digest,
             page_id, page_license, text_license, "b" * 64),
        )
        connection.execute(
            """INSERT INTO htr_models
               (model_name, model_version, engine_version, artifact_sha256,
                artifact_license, training_export_id, created_by)
               VALUES ('m10-synthetic-model', '0.1', '7.3.0', %s,
                       'synthetic-only', %s, %s)""",
            ("d" * 64, second_export_id, approver_id),
        )
        connection.execute(
            """INSERT INTO htr_training_jobs
               (dataset_export_id, requested_by, model_name, model_version,
                artifact_license, architecture, epochs, batch_size, seed)
               VALUES (%s, %s, 'm10-synthetic-job', '0.1',
                       'synthetic-only', 'vgsl', 1, 1, 7)""",
            (second_export_id, approver_id),
        )

        # Withdrawing the text license must cascade just like withdrawing the image license.
        connection.execute(
            "UPDATE licenses SET allows_training = FALSE WHERE id = %s",
            (text_license,),
        )
        assert connection.execute(
            "SELECT status FROM htr_dataset_exports WHERE id = %s", (second_export_id,)
        ).fetchone()["status"] == "revoked"
        assert connection.execute(
            "SELECT status FROM htr_models WHERE training_export_id = %s", (second_export_id,)
        ).fetchone()["status"] == "revoked"
        assert connection.execute(
            "SELECT status FROM htr_training_jobs WHERE dataset_export_id = %s", (second_export_id,)
        ).fetchone()["status"] == "revoked"

        events = connection.execute(
            """SELECT event_type, approval_status FROM htr_training_approval_events
               WHERE approval_id = %s ORDER BY id""",
            (approval_id,),
        ).fetchall()
        assert [(row["event_type"], row["approval_status"]) for row in events] == [
            ("approved", "active"), ("revoked", "revoked"), ("reapproved", "active")
        ]
        assert connection.execute(
            "SELECT 1 FROM training_eligible_revisions WHERE revision_id = %s",
            (revision_id,),
        ).fetchone() is None

        with pytest.raises(psycopg.errors.RaiseException, match="append-only"):
            connection.execute(
                "UPDATE htr_training_approval_events SET approval_note = 'tampered' WHERE id = %s",
                (first_event_id,),
            )
        connection.rollback()
