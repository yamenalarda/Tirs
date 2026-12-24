from __future__ import annotations

import csv
import hashlib
import io
import os
import uuid
from pathlib import Path

import psycopg
import pytest
from fastapi.testclient import TestClient
from psycopg.conninfo import make_conninfo

from app import main
from app.dictionary_import import parse_dictionary_csv

HEADERS = [
    "lemma", "normalized_lemma", "language_code", "dialect_code",
    "entry_grammatical_note", "sense_number", "gloss", "gloss_language",
    "definition", "sense_grammatical_note", "evidence_note",
]


def make_csv(rows):
    stream = io.StringIO(newline="")
    writer = csv.DictWriter(stream, fieldnames=HEADERS)
    writer.writeheader()
    writer.writerows(rows)
    return stream.getvalue().encode("utf-8")


def row(**changes):
    values = {
        "lemma": "ܫܠܡܐ", "normalized_lemma": "ܫܠܡܐ",
        "language_code": "syc", "dialect_code": "CPA",
        "entry_grammatical_note": "", "sense_number": "1",
        "gloss": "peace", "gloss_language": "en", "definition": "",
        "sense_grammatical_note": "", "evidence_note": "",
    }
    values.update(changes)
    return values


def test_csv_groups_senses_and_preserves_syriac():
    entries, row_count = parse_dictionary_csv(
        make_csv([row(), row(sense_number="2", gloss="greeting")])
    )
    assert row_count == 2
    assert len(entries) == 1
    assert entries[0]["lemma"] == "ܫܠܡܐ"
    assert [sense["sense_number"] for sense in entries[0]["senses"]] == [1, 2]


def test_csv_accepts_bom_and_normalizes_only_lookup_key():
    entries, _ = parse_dictionary_csv(b"\xef\xbb\xbf" + make_csv([
        row(normalized_lemma="  ܫܠܡܐ  ")
    ]))
    assert entries[0]["lemma"] == "ܫܠܡܐ"
    assert entries[0]["normalized_lemma"] == "ܫܠܡܐ"


@pytest.mark.parametrize("changes, message", [
    ({"lemma": "latin"}, "Syriac Unicode"),
    ({"dialect_code": "AR"}, "only explicitly scoped CPA"),
    ({"sense_number": "0"}, "positive integer"),
    ({"gloss": ""}, "missing values"),
])
def test_csv_rejects_invalid_rows(changes, message):
    with pytest.raises(ValueError, match=message):
        parse_dictionary_csv(make_csv([row(**changes)]))


def test_csv_rejects_duplicate_sense_numbers():
    with pytest.raises(ValueError, match="duplicate sense number"):
        parse_dictionary_csv(make_csv([row(), row(gloss="hello")]))


def test_csv_rejects_bad_encoding_headers_and_unknown_columns():
    with pytest.raises(ValueError, match="UTF-8"):
        parse_dictionary_csv(b"\xff\xfe")
    with pytest.raises(ValueError, match="Missing required columns"):
        parse_dictionary_csv(b"lemma,gloss\n")
    with pytest.raises(ValueError, match="duplicate column"):
        parse_dictionary_csv(("lemma,lemma," + ",".join(HEADERS[1:]) + "\n").encode())
    with pytest.raises(ValueError, match="Unknown columns"):
        parse_dictionary_csv((",".join(HEADERS + ["approved"]) + "\n").encode())


@pytest.fixture()
def dictionary_client(monkeypatch):
    database_url = os.environ.get("TIRS_TEST_DATABASE_URL")
    if not database_url:
        pytest.skip("Set TIRS_TEST_DATABASE_URL to run PostgreSQL integration tests")
    schema = f"tirs_m7_{uuid.uuid4().hex}"
    with psycopg.connect(database_url, autocommit=True) as admin:
        admin.execute(f'CREATE SCHEMA "{schema}"')
    isolated_url = make_conninfo(database_url, options=f"-c search_path={schema}")
    try:
        with psycopg.connect(isolated_url) as connection:
            migrations = Path(__file__).resolve().parents[1] / "migrations"
            for path in sorted(migrations.glob("*.sql")):
                connection.execute(path.read_text(encoding="utf-8"), prepare=False)
            user_id = connection.execute(
                """INSERT INTO users (email, password_hash, role, account_status, email_verified_at)
                   VALUES ('m7-admin@example.test', 'unused', 'admin', 'active', NOW())
                   RETURNING id"""
            ).fetchone()[0]
            token = "m7-test-session-token-0123456789"
            connection.execute(
                """INSERT INTO auth_sessions (user_id, token_hash, expires_at)
                   VALUES (%s, %s, NOW() + INTERVAL '10 minutes')""",
                (user_id, hashlib.sha256(token.encode()).hexdigest()),
            )
            license_id = connection.execute(
                """INSERT INTO licenses
                   (license_code, name, allows_display, review_status, reviewed_by, reviewed_at)
                   VALUES ('M7-DISPLAY', 'M7 test display', TRUE, 'verified', 'test-admin', NOW())
                   RETURNING id"""
            ).fetchone()[0]
            source_id = connection.execute(
                """INSERT INTO dictionary_sources
                   (title, bibliographic_citation, license_id, language_scope, source_type)
                   VALUES ('Synthetic CPA test source', 'Synthetic fixture only', %s, 'CPA', 'test')
                   RETURNING id""",
                (license_id,),
            ).fetchone()[0]
        monkeypatch.setenv("DATABASE_URL", isolated_url)
        yield TestClient(main.app), token, source_id, license_id, isolated_url
    finally:
        with psycopg.connect(database_url, autocommit=True) as admin:
            admin.execute(f'DROP SCHEMA IF EXISTS "{schema}" CASCADE')


def test_admin_csv_import_is_previewed_audited_and_not_public_until_reviewed(dictionary_client):
    client, token, source_id, license_id, database_url = dictionary_client
    headers = {"Authorization": f"Bearer {token}"}
    files = {"file": ("cpa.csv", make_csv([
        row(), row(sense_number="2", gloss="greeting")
    ]), "text/csv")}
    data = {
        "source_id": str(source_id),
        "entry_license_id": str(license_id),
        "sense_license_id": str(license_id),
    }
    preview = client.post("/api/v1/admin/dictionary/imports/preview",
                          headers=headers, files=files, data=data)
    assert preview.status_code == 200
    assert preview.json()["rows"] == 2
    assert preview.json()["entries"] == 1
    assert preview.json()["senses"] == 2

    committed = client.post("/api/v1/admin/dictionary/imports",
                            headers=headers, files=files, data=data)
    assert committed.status_code == 201
    result = committed.json()
    assert result["status"] == "imported_pending_review"
    assert result["entries"] == 1
    assert client.get("/api/v1/dictionary/entries?q=ܫܠܡܐ").json() == []

    with psycopg.connect(database_url) as connection:
        entry = connection.execute(
            "SELECT entry_status, import_batch_id FROM dictionary_entries"
        ).fetchone()
        senses = connection.execute(
            "SELECT count(*) FROM dictionary_entry_senses"
        ).fetchone()[0]
        audit = connection.execute(
            "SELECT count(*) FROM audit_events WHERE event_type = 'dictionary.csv_imported'"
        ).fetchone()[0]
    assert entry[0] == "pending"
    assert entry[1] == result["batch_id"]
    assert senses == 2
    assert audit == 1

    duplicate = client.post("/api/v1/admin/dictionary/imports",
                            headers=headers, files=files, data=data)
    assert duplicate.status_code == 409


def test_dictionary_import_requires_admin(dictionary_client):
    client, _, source_id, license_id, _ = dictionary_client
    response = client.post(
        "/api/v1/admin/dictionary/imports/preview",
        files={"file": ("x.csv", make_csv([row()]), "text/csv")},
        data={"source_id": source_id, "entry_license_id": license_id,
              "sense_license_id": license_id},
    )
    assert response.status_code == 401
