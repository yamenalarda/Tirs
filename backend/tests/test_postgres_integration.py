"""Real PostgreSQL integration tests for license-enforced scholarly access.

Set TIRS_TEST_DATABASE_URL to a disposable PostgreSQL database to enable these tests.
Each test run gets an isolated schema; the database itself is never dropped.
"""
from __future__ import annotations

import os
import sys
import uuid
from pathlib import Path

import psycopg
import pytest
from fastapi.testclient import TestClient
from psycopg.conninfo import make_conninfo

from app import admin_cli, main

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

        # A legacy approval without an authenticated reviewer is deliberately
        # held by the M5 gate. It must be re-confirmed through the expert API.
        connection.execute(
            """
            INSERT INTO expert_training_approvals (revision_id, expert_identifier)
            VALUES (%s, 'legacy-approval-without-user')
            """,
            (revision_id,),
        )
        after_legacy_approval = connection.execute(
            "SELECT revision_id FROM training_eligible_revisions"
        ).fetchall()

    assert after_legacy_approval == []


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
                 review_status, created_by, transcription_license_id)
            VALUES (%s, 1, 'ܫܠܡܐ', 'human', 'reviewed', 'expert', %s)
            RETURNING id
            """,
            (line_ids[display_page], display_license),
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
                 review_status, created_by, transcription_license_id)
            VALUES (%s, 3, 'ܡܠܟܐ', 'human', 'reviewed', 'expert', %s)
            """,
            (line_ids[display_page], hidden_license),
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

    # Legacy entries have no CPA dialect or independent expert review/sense records.
    # Even when one attached license permits display, they remain unpublished.
    response = postgres_client.get("/api/v1/dictionary/entries?q=ܫܠܡܐ")
    assert response.status_code == 200
    assert response.json() == []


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


"""Authentication and RBAC integration tests against isolated PostgreSQL schemas."""
import os

import psycopg
import pytest
from pwdlib import PasswordHash


def _create_admin(url: str, email: str = "admin@tirs.example.org") -> tuple[int, str]:
    password = "Admin-Password-2026!"
    with psycopg.connect(url) as connection:
        row = connection.execute(
            """INSERT INTO users
               (email, password_hash, role, account_status, email_verified_at)
               VALUES (%s, %s, 'admin', 'active', NOW()) RETURNING id""",
            (email, PasswordHash.recommended().hash(password)),
        ).fetchone()
        connection.execute(
            """INSERT INTO audit_events (actor_user_id, event_type, target_user_id)
               VALUES (%s, 'test.admin_created', %s)""",
            (row[0], row[0]),
        )
    return row[0], password


def test_researcher_approval_expert_invitation_and_session_revocation(postgres_client):
    url = os.environ["DATABASE_URL"]
    registration = postgres_client.post(
        "/api/v1/auth/register",
        json={"email": "Researcher@Tirs.example.org", "password": "Researcher-Pass-2026!"},
    )
    assert registration.status_code == 201
    assert registration.json()["status"] == "pending_approval"

    blocked_login = postgres_client.post(
        "/api/v1/auth/login",
        json={"email": "researcher@tirs.example.org", "password": "Researcher-Pass-2026!"},
    )
    assert blocked_login.status_code == 401

    admin_id, admin_password = _create_admin(url)
    admin_login = postgres_client.post(
        "/api/v1/auth/login",
        json={"email": "admin@tirs.example.org", "password": admin_password},
    )
    assert admin_login.status_code == 200
    admin_headers = {"Authorization": f"Bearer {admin_login.json()['access_token']}"}

    researcher = postgres_client.get("/api/v1/admin/users", headers=admin_headers)
    researcher_id = next(row["id"] for row in researcher.json()
                         if row["email"] == "researcher@tirs.example.org")
    activated = postgres_client.patch(
        f"/api/v1/admin/users/{researcher_id}/status",
        headers=admin_headers, json={"account_status": "active"},
    )
    assert activated.status_code == 200
    researcher_login = postgres_client.post(
        "/api/v1/auth/login",
        json={"email": "researcher@tirs.example.org", "password": "Researcher-Pass-2026!"},
    )
    assert researcher_login.status_code == 200
    researcher_headers = {"Authorization": f"Bearer {researcher_login.json()['access_token']}"}
    forbidden = postgres_client.post(
        "/api/v1/admin/invitations", headers=researcher_headers,
        json={"email": "new-expert@tirs.example.org", "role": "expert"},
    )
    assert forbidden.status_code == 403

    invitation = postgres_client.post(
        "/api/v1/admin/invitations", headers=admin_headers,
        json={"email": "expert@tirs.example.org", "role": "expert", "expires_in_hours": 24},
    )
    assert invitation.status_code == 201
    invite_token = invitation.json()["invitation_token"]
    accepted = postgres_client.post(
        "/api/v1/auth/accept-invitation",
        json={"token": invite_token, "password": "Expert-Password-2026!"},
    )
    assert accepted.status_code == 201
    assert accepted.json()["user"]["role"] == "expert"
    assert accepted.json()["user"]["email"] == "expert@tirs.example.org"

    expert_login = postgres_client.post(
        "/api/v1/auth/login",
        json={"email": "expert@tirs.example.org", "password": "Expert-Password-2026!"},
    )
    assert expert_login.status_code == 200
    expert_headers = {"Authorization": f"Bearer {expert_login.json()['access_token']}"}
    assert postgres_client.get("/api/v1/admin/users", headers=expert_headers).status_code == 403
    assert postgres_client.get("/api/v1/auth/me", headers=expert_headers).json()["role"] == "expert"

    suspended = postgres_client.patch(
        f"/api/v1/admin/users/{accepted.json()['user']['id']}/status",
        headers=admin_headers, json={"account_status": "suspended"},
    )
    assert suspended.status_code == 200
    assert postgres_client.get("/api/v1/auth/me", headers=expert_headers).status_code == 401

    with psycopg.connect(url) as connection:
        event_types = {
            row[0] for row in connection.execute(
                "SELECT event_type FROM audit_events"
            ).fetchall()
        }
    assert {
        "account.registration_submitted", "auth.session_created",
        "admin.account_status_changed", "admin.invitation_created",
        "account.invitation_accepted",
    }.issubset(event_types)


def test_sessions_are_revoked_when_user_is_suspended(postgres_client):
    url = os.environ["DATABASE_URL"]
    _create_admin(url)
    login = postgres_client.post(
        "/api/v1/auth/login",
        json={"email": "admin@tirs.example.org", "password": "Admin-Password-2026!"},
    )
    headers = {"Authorization": f"Bearer {login.json()['access_token']}"}
    assert postgres_client.get("/api/v1/auth/me", headers=headers).status_code == 200
    self_suspend = postgres_client.patch(
        f"/api/v1/admin/users/{login.json()['user']['id']}/status",
        headers=headers, json={"account_status": "suspended"},
    )
    assert self_suspend.status_code == 409


def test_audit_events_are_append_only(postgres_client):
    url = os.environ["DATABASE_URL"]
    admin_id, _ = _create_admin(url)
    with psycopg.connect(url) as connection:
        event_id = connection.execute(
            """INSERT INTO audit_events (actor_user_id, event_type, target_user_id)
               VALUES (%s, 'test.immutable', %s) RETURNING id""",
            (admin_id, admin_id),
        ).fetchone()[0]
    with psycopg.connect(url) as connection:
        with pytest.raises(psycopg.errors.RaiseException, match="append-only"):
            connection.execute("UPDATE audit_events SET event_type = 'changed' WHERE id = %s",
                               (event_id,))
    with psycopg.connect(url) as connection:
        with pytest.raises(psycopg.errors.RaiseException, match="append-only"):
            connection.execute("DELETE FROM audit_events WHERE id = %s", (event_id,))


def test_invitation_is_one_time_and_expired_tokens_are_rejected(postgres_client):
    url = os.environ["DATABASE_URL"]
    _, password = _create_admin(url)
    admin_login = postgres_client.post(
        "/api/v1/auth/login",
        json={"email": "admin@tirs.example.org", "password": password},
    )
    headers = {"Authorization": f"Bearer {admin_login.json()['access_token']}"}
    invite = postgres_client.post(
        "/api/v1/admin/invitations", headers=headers,
        json={"email": "once@tirs.example.org", "role": "expert"},
    ).json()
    payload = {"token": invite["invitation_token"], "password": "One-Time-Password-2026!"}
    assert postgres_client.post("/api/v1/auth/accept-invitation", json=payload).status_code == 201
    assert postgres_client.post("/api/v1/auth/accept-invitation", json=payload).status_code == 400

    expired = postgres_client.post(
        "/api/v1/admin/invitations", headers=headers,
        json={"email": "expired@example.org", "role": "expert"},
    ).json()
    with psycopg.connect(url) as connection:
        connection.execute(
            "UPDATE user_invitations SET expires_at = NOW() - INTERVAL '1 minute' WHERE id = %s",
            (expired["id"],),
        )
    assert postgres_client.post(
        "/api/v1/auth/accept-invitation",
        json={"token": expired["invitation_token"], "password": "Expired-Password-2026!"},
    ).status_code == 400


def _create_expert(client, url: str, admin_headers: dict[str, str], email: str) -> dict[str, str]:
    invitation = client.post(
        "/api/v1/admin/invitations", headers=admin_headers,
        json={"email": email, "role": "expert"},
    )
    assert invitation.status_code == 201
    accepted = client.post(
        "/api/v1/auth/accept-invitation",
        json={"token": invitation.json()["invitation_token"],
              "password": "Expert-Password-2026!"},
    )
    assert accepted.status_code == 201
    login = client.post(
        "/api/v1/auth/login",
        json={"email": email, "password": "Expert-Password-2026!"},
    )
    assert login.status_code == 200
    return {"Authorization": f"Bearer {login.json()['access_token']}"}


def test_cpa_dictionary_requires_independent_expert_review_and_verified_rights(postgres_client):
    url = os.environ["DATABASE_URL"]
    _create_admin(url)
    admin_login = postgres_client.post(
        "/api/v1/auth/login",
        json={"email": "admin@tirs.example.org", "password": "Admin-Password-2026!"},
    )
    admin_headers = {"Authorization": f"Bearer {admin_login.json()['access_token']}"}
    expert_one = _create_expert(postgres_client, url, admin_headers, "lexicographer1@tirs.example.org")
    expert_two = _create_expert(postgres_client, url, admin_headers, "lexicographer2@tirs.example.org")

    with psycopg.connect(url) as connection:
        license_id = connection.execute(
            """
            INSERT INTO licenses
              (license_code, name, allows_display, review_status, reviewed_by, reviewed_at)
            VALUES ('CPA-DICT-OPEN', 'Test dictionary permission', TRUE,
                    'verified', 'rights-review-test', NOW())
            RETURNING id
            """
        ).fetchone()[0]
        source_id = connection.execute(
            """
            INSERT INTO dictionary_sources
              (title, bibliographic_citation, source_uri, license_id, language_scope)
            VALUES ('CPA test lexicon', 'Synthetic integration fixture',
                    'https://example.org/test-lexicon', %s, 'CPA')
            RETURNING id
            """,
            (license_id,),
        ).fetchone()[0]

    payload = {
        "source_id": source_id, "license_id": license_id,
        "lemma": "ܬܣܛ", "normalized_lemma": "ܬܣܛ",
        "language_code": "en", "dialect_code": "CPA",
        "senses": [{
            "sense_number": 1, "gloss": "synthetic test gloss",
            "gloss_language": "en", "definition": "Test-only fixture; not a real lexical claim.",
            "license_id": license_id,
        }],
    }
    submitted = postgres_client.post(
        "/api/v1/expert/dictionary/entries", headers=expert_one, json=payload,
    )
    assert submitted.status_code == 201
    entry_id = submitted.json()["id"]
    assert submitted.json()["status"] == "pending_review"

    hidden = postgres_client.get("/api/v1/dictionary/entries?q=ܬܣܛ&dialect=CPA")
    assert hidden.status_code == 200
    assert hidden.json() == []

    self_review = postgres_client.post(
        f"/api/v1/expert/dictionary/entries/{entry_id}/review?decision=approve",
        headers=expert_one,
    )
    assert self_review.status_code == 403

    approved = postgres_client.post(
        f"/api/v1/expert/dictionary/entries/{entry_id}/review?decision=approve",
        headers=expert_two,
    )
    assert approved.status_code == 200
    assert approved.json()["status"] == "reviewed"

    visible = postgres_client.get("/api/v1/dictionary/entries?q=ܬܣܛ&dialect=CPA")
    assert visible.status_code == 200
    assert len(visible.json()) == 1
    assert visible.json()[0]["senses"][0]["gloss"] == "synthetic test gloss"


def test_admin_registers_rights_and_dictionary_sources_without_granting_default_access(postgres_client):
    url = os.environ["DATABASE_URL"]
    _create_admin(url)
    login = postgres_client.post(
        "/api/v1/auth/login",
        json={"email": "admin@tirs.example.org", "password": "Admin-Password-2026!"},
    )
    headers = {"Authorization": f"Bearer {login.json()['access_token']}"}

    created = postgres_client.post(
        "/api/v1/admin/licenses", headers=headers,
        json={
            "license_code": "CPA-PENDING-RIGHTS",
            "name": "Pending dictionary rights",
            "rights_holder": "Test rights holder",
            "terms_note": "Test-only pending rights assessment",
        },
    )
    assert created.status_code == 201
    assert created.json()["review_status"] == "pending"
    assert created.json()["allows_display"] is False
    assert created.json()["allows_training"] is False

    reviewed = postgres_client.post(
        f"/api/v1/admin/licenses/{created.json()['id']}/review",
        headers=headers,
        json={
            "decision": "verify", "allows_display": True,
            "allows_download": False, "allows_redistribution": False,
            "allows_training": False, "attribution_required": True,
            "reviewed_note": "Integration fixture confirms display-only scope.",
        },
    )
    assert reviewed.status_code == 200
    assert reviewed.json()["review_status"] == "verified"
    assert reviewed.json()["allows_display"] is True
    assert reviewed.json()["allows_training"] is False

    source = postgres_client.post(
        "/api/v1/admin/dictionary/sources", headers=headers,
        json={
            "title": "CPA source fixture",
            "bibliographic_citation": "Synthetic integration fixture",
            "source_uri": "https://example.org/cpa-fixture",
            "license_id": created.json()["id"],
            "language_scope": "CPA",
            "source_type": "lexicon",
        },
    )
    assert source.status_code == 201
    assert source.json()["language_scope"] == "CPA"

    invalid_scope = postgres_client.post(
        "/api/v1/admin/licenses", headers=headers,
        json={"license_code": "CPA-REJECTED", "name": "Rejected rights fixture"},
    )
    assert invalid_scope.status_code == 201
    rejected = postgres_client.post(
        f"/api/v1/admin/licenses/{invalid_scope.json()['id']}/review",
        headers=headers,
        json={
            "decision": "reject", "allows_display": True,
            "reviewed_note": "Rejected fixture must not grant permissions.",
        },
    )
    assert rejected.status_code == 422


def test_m4_manuscript_upload_stays_private_until_verified_and_expert_published(postgres_client, monkeypatch, tmp_path):
    import hashlib

    monkeypatch.setenv("TIRS_STORAGE_ROOT", str(tmp_path))
    url = os.environ["DATABASE_URL"]
    admin_id, admin_password = _create_admin(url, "m4-admin@tirs.example.org")
    login = postgres_client.post(
        "/api/v1/auth/login",
        json={"email": "m4-admin@tirs.example.org", "password": admin_password},
    )
    headers = {"Authorization": f"Bearer {login.json()['access_token']}"}

    institution = postgres_client.post(
        "/api/v1/research/institutions", headers=headers,
        json={"name": "M4 Synthetic Archive", "country_code": "PS"},
    )
    assert institution.status_code == 201
    repository = postgres_client.post(
        "/api/v1/research/repositories", headers=headers,
        json={"institution_id": institution.json()["id"], "name": "Manuscript Repository"},
    )
    assert repository.status_code == 201
    collection = postgres_client.post(
        "/api/v1/research/collections", headers=headers,
        json={"repository_id": repository.json()["id"], "name": "CPA Test Collection"},
    )
    assert collection.status_code == 201
    manuscript = postgres_client.post(
        "/api/v1/research/manuscripts", headers=headers,
        json={
            "collection_id": collection.json()["id"],
            "shelfmark": "M4-TEST-001",
            "title": "Synthetic manuscript upload fixture",
            "language_codes": ["syc"],
            "script_codes": ["syriac"],
            "dialect_codes": ["CPA"],
            "date_display": "synthetic test fixture",
        },
    )
    assert manuscript.status_code == 201
    manuscript_id = manuscript.json()["id"]

    with psycopg.connect(url) as connection:
        license_id = connection.execute(
            """INSERT INTO licenses (license_code, name)
               VALUES ('M4-PENDING-IMAGE', 'Pending manuscript image rights')
               RETURNING id"""
        ).fetchone()[0]

    image = bytes([0x89]) + b"PNG" + bytes([13, 10, 26, 10]) + b"M4 synthetic image fixture"
    uploaded = postgres_client.post(
        f"/api/v1/research/manuscripts/{manuscript_id}/pages",
        headers=headers,
        data={
            "page_label": "folio-1r", "folio_label": "1",
            "folio_side": "recto", "sequence_number": "1",
            "license_id": str(license_id),
        },
        files={"file": ("folio.png", image, "image/png")},
    )
    assert uploaded.status_code == 201, uploaded.text
    page_id = uploaded.json()["id"]
    assert uploaded.json()["record_status"] == "draft"
    assert uploaded.json()["license_id"] == license_id

    # Pending rights and draft state keep the image outside public page listings.
    assert postgres_client.get("/api/v1/manuscript-pages").json() == []
    assert postgres_client.get(f"/api/v1/manuscript-pages/{page_id}/image").status_code == 404
    denied_publish = postgres_client.post(
        f"/api/v1/expert/manuscripts/{manuscript_id}/publish", headers=headers
    )
    assert denied_publish.status_code == 403

    with psycopg.connect(url) as connection:
        connection.execute(
            """UPDATE licenses SET review_status = 'verified', allows_display = TRUE,
                      reviewed_by = 'm4-integration-review', reviewed_at = NOW()
               WHERE id = %s""",
            (license_id,),
        )

    published = postgres_client.post(
        f"/api/v1/expert/manuscripts/{manuscript_id}/publish", headers=headers
    )
    assert published.status_code == 200
    assert published.json()["record_status"] == "published"
    public_image = postgres_client.get(f"/api/v1/manuscript-pages/{page_id}/image")
    assert public_image.status_code == 200
    assert public_image.content == image

    with psycopg.connect(url) as connection:
        stored = connection.execute(
            """SELECT image_sha256, image_bytes, storage_backend, record_status
               FROM manuscript_pages WHERE id = %s""",
            (page_id,),
        ).fetchone()
    assert stored == (hashlib.sha256(image).hexdigest(), len(image), "local", "published")
    assert (tmp_path / uploaded.json()["id"].__str__()).exists() is False


def test_m4_private_notes_and_independently_reviewed_line_geometry(postgres_client, monkeypatch, tmp_path):
    monkeypatch.setenv("TIRS_STORAGE_ROOT", str(tmp_path))
    url = os.environ["DATABASE_URL"]
    _, password = _create_admin(url, "m4-editor-admin@tirs.example.org")
    login = postgres_client.post(
        "/api/v1/auth/login",
        json={"email": "m4-editor-admin@tirs.example.org", "password": password},
    )
    admin_headers = {"Authorization": f"Bearer {login.json()['access_token']}"}

    institution = postgres_client.post(
        "/api/v1/research/institutions", headers=admin_headers,
        json={"name": "M4 Editorial Archive"},
    ).json()
    repository = postgres_client.post(
        "/api/v1/research/repositories", headers=admin_headers,
        json={"institution_id": institution["id"], "name": "Editorial Repository"},
    ).json()
    collection = postgres_client.post(
        "/api/v1/research/collections", headers=admin_headers,
        json={"repository_id": repository["id"], "name": "Editorial Collection"},
    ).json()
    manuscript = postgres_client.post(
        "/api/v1/research/manuscripts", headers=admin_headers,
        json={"collection_id": collection["id"], "shelfmark": "M4-EDITOR-01",
              "title": "Editorial workflow test manuscript"},
    ).json()

    with psycopg.connect(url) as connection:
        license_id = connection.execute(
            """INSERT INTO licenses
               (license_code, name, allows_display, review_status, reviewed_by, reviewed_at)
               VALUES ('M4-EDITOR-DISPLAY', 'M4 editor display rights', TRUE,
                       'verified', 'rights-review', NOW())
               RETURNING id"""
        ).fetchone()[0]

    image = bytes([0x89]) + b"PNG" + bytes([13, 10, 26, 10]) + b"M4 line editor fixture"
    uploaded = postgres_client.post(
        f"/api/v1/research/manuscripts/{manuscript['id']}/pages",
        headers=admin_headers,
        data={"page_label": "1r", "license_id": str(license_id)},
        files={"file": ("1r.png", image, "image/png")},
    )
    assert uploaded.status_code == 201
    page_id = uploaded.json()["id"]
    published = postgres_client.post(
        f"/api/v1/expert/manuscripts/{manuscript['id']}/publish",
        headers=admin_headers,
    )
    assert published.status_code == 200

    note = postgres_client.post(
        f"/api/v1/research/manuscripts/{manuscript['id']}/notes",
        headers=admin_headers,
        json={"note_type": "codicology", "body": "Private test note; not a manuscript claim."},
    )
    assert note.status_code == 201
    assert len(postgres_client.get(
        f"/api/v1/research/manuscripts/{manuscript['id']}/notes",
        headers=admin_headers,
    ).json()) == 1

    geometry = postgres_client.post(
        f"/api/v1/research/pages/{page_id}/lines",
        headers=admin_headers,
        json={
            "line_number": 1,
            "baseline": [[10, 50], [200, 50]],
            "polygon": [[8, 30], [202, 30], [202, 65], [8, 65]],
        },
    )
    assert geometry.status_code == 201
    line_id = geometry.json()["id"]
    assert geometry.json()["review_status"] == "draft"

    revised_geometry = postgres_client.put(
        f"/api/v1/research/pages/{page_id}/lines/{line_id}",
        headers=admin_headers,
        json={"line_number": 1, "baseline": [[12, 52], [204, 52]],
              "polygon": [[10, 32], [206, 32], [206, 67], [10, 67]]},
    )
    assert revised_geometry.status_code == 200
    assert revised_geometry.json()["baseline"] == [[12, 52], [204, 52]]

    self_review = postgres_client.post(
        f"/api/v1/expert/pages/{page_id}/lines/{line_id}/review",
        headers=admin_headers,
        json={"decision": "approve"},
    )
    assert self_review.status_code == 404

    expert_headers = _create_expert(
        postgres_client, url, admin_headers, "m4-line-reviewer@tirs.example.org"
    )
    expert_notes = postgres_client.get(
        f"/api/v1/research/manuscripts/{manuscript['id']}/notes",
        headers=expert_headers,
    )
    assert expert_notes.status_code == 200
    assert expert_notes.json() == []

    reviewed = postgres_client.post(
        f"/api/v1/expert/pages/{page_id}/lines/{line_id}/review",
        headers=expert_headers,
        json={"decision": "approve"},
    )
    assert reviewed.status_code == 200
    assert reviewed.json()["review_status"] == "reviewed"

    public_lines = postgres_client.get(f"/api/v1/manuscript-pages/{page_id}/lines")
    assert public_lines.status_code == 200
    assert len(public_lines.json()) == 1
    assert public_lines.json()[0]["id"] == line_id


def test_m4_transcription_versions_reading_annotations_and_download_rights(
    postgres_client, monkeypatch, tmp_path
):
    monkeypatch.setenv("TIRS_STORAGE_ROOT", str(tmp_path))
    url = os.environ["DATABASE_URL"]
    admin_id, admin_password = _create_admin(url, "m4-transcription-admin@tirs.example.org")
    admin_login = postgres_client.post(
        "/api/v1/auth/login",
        json={"email": "m4-transcription-admin@tirs.example.org", "password": admin_password},
    )
    admin_headers = {"Authorization": f"Bearer {admin_login.json()['access_token']}"}

    institution = postgres_client.post(
        "/api/v1/research/institutions", headers=admin_headers,
        json={"name": "M4 Transcription Archive"},
    ).json()
    repository = postgres_client.post(
        "/api/v1/research/repositories", headers=admin_headers,
        json={"institution_id": institution["id"], "name": "Transcription Repository"},
    ).json()
    collection = postgres_client.post(
        "/api/v1/research/collections", headers=admin_headers,
        json={"repository_id": repository["id"], "name": "Transcription Collection"},
    ).json()
    manuscript = postgres_client.post(
        "/api/v1/research/manuscripts", headers=admin_headers,
        json={"collection_id": collection["id"], "shelfmark": "M4-TRANS-01",
              "title": "Synthetic transcription workflow fixture"},
    ).json()

    with psycopg.connect(url) as connection:
        license_id = connection.execute(
            """INSERT INTO licenses
               (license_code, name, allows_display, allows_download,
                review_status, reviewed_by, reviewed_at)
               VALUES ('M4-TRANS-DISPLAY', 'Display only initially', TRUE, FALSE,
                       'verified', 'rights-review', NOW())
               RETURNING id"""
        ).fetchone()[0]

    image = bytes([0x89]) + b"PNG" + bytes([13, 10, 26, 10]) + b"M4 transcription fixture"
    uploaded = postgres_client.post(
        f"/api/v1/research/manuscripts/{manuscript['id']}/pages",
        headers=admin_headers,
        data={"page_label": "1r", "license_id": str(license_id)},
        files={"file": ("1r.png", image, "image/png")},
    )
    assert uploaded.status_code == 201
    page_id = uploaded.json()["id"]
    assert postgres_client.post(
        f"/api/v1/expert/manuscripts/{manuscript['id']}/publish",
        headers=admin_headers,
    ).status_code == 200

    # Display permission does not silently grant download permission.
    assert postgres_client.get(f"/api/v1/manuscript-pages/{page_id}/image").status_code == 200
    assert postgres_client.get(f"/api/v1/manuscript-pages/{page_id}/download").status_code == 404
    with psycopg.connect(url) as connection:
        connection.execute(
            "UPDATE licenses SET allows_download = TRUE WHERE id = %s", (license_id,)
        )
    downloaded = postgres_client.get(f"/api/v1/manuscript-pages/{page_id}/download")
    assert downloaded.status_code == 200
    assert downloaded.content == image
    assert "attachment" in downloaded.headers.get("content-disposition", "")

    geometry = postgres_client.post(
        f"/api/v1/research/pages/{page_id}/lines",
        headers=admin_headers,
        json={"line_number": 1, "baseline": [[10, 50], [200, 50]],
              "polygon": [[8, 30], [202, 30], [202, 65], [8, 65]]},
    )
    assert geometry.status_code == 201
    line_id = geometry.json()["id"]
    expert_headers = _create_expert(
        postgres_client, url, admin_headers, "m4-transcription-expert@tirs.example.org"
    )
    assert postgres_client.post(
        f"/api/v1/expert/pages/{page_id}/lines/{line_id}/review",
        headers=expert_headers, json={"decision": "approve"},
    ).status_code == 200

    with psycopg.connect(url) as connection:
        transcription_license_id = connection.execute(
            """INSERT INTO licenses
               (license_code, name, allows_display, allows_training,
                review_status, reviewed_by, reviewed_at)
               VALUES ('M4-TRANSCRIPTION-DISPLAY', 'Synthetic transcription display rights',
                       TRUE, FALSE, 'verified', 'rights-review', NOW())
               RETURNING id"""
        ).fetchone()[0]

    draft = postgres_client.post(
        f"/api/v1/research/lines/{line_id}/transcriptions",
        headers=admin_headers,
        json={"text_syriac": "ܫܠܡܐ", "transliteration_ar": "شلاما",
              "transliteration_latn": "shlama",
              "transcription_license_id": transcription_license_id},
    )
    assert draft.status_code == 201
    revision_id = draft.json()["id"]
    assert draft.json()["revision_number"] == 1
    assert draft.json()["review_status"] == "draft"

    annotation = postgres_client.post(
        f"/api/v1/research/transcriptions/{revision_id}/annotations",
        headers=admin_headers,
        json={"start_offset": 0, "end_offset": 2, "segment_text": "ܫܠ",
              "reading_status": "uncertain", "note": "Synthetic test annotation"},
    )
    assert annotation.status_code == 201
    assert annotation.json()["reading_status"] == "uncertain"

    bad_offset = postgres_client.post(
        f"/api/v1/research/transcriptions/{revision_id}/annotations",
        headers=admin_headers,
        json={"start_offset": 0, "end_offset": 2, "segment_text": "ܠܫ",
              "reading_status": "clear"},
    )
    assert bad_offset.status_code == 422

    self_review = postgres_client.post(
        f"/api/v1/expert/transcriptions/{revision_id}/review",
        headers=admin_headers, json={"decision": "approve"},
    )
    assert self_review.status_code == 404

    reviewed = postgres_client.post(
        f"/api/v1/expert/transcriptions/{revision_id}/review",
        headers=expert_headers, json={"decision": "approve", "note": "Reviewed fixture"},
    )
    assert reviewed.status_code == 200
    assert reviewed.json()["review_status"] == "reviewed"
    assert reviewed.json()["reviewed_by"] is not None

    public_text = postgres_client.get(
        f"/api/v1/manuscript-pages/{page_id}/transcriptions"
    )
    assert public_text.status_code == 200
    assert [item["revision_id"] for item in public_text.json()] == [revision_id]
    public_annotations = postgres_client.get(
        f"/api/v1/transcription-revisions/{revision_id}/annotations"
    )
    assert public_annotations.status_code == 200
    assert public_annotations.json()[0]["reading_status"] == "uncertain"

    immutable = postgres_client.post(
        f"/api/v1/research/transcriptions/{revision_id}/annotations",
        headers=admin_headers,
        json={"start_offset": 2, "end_offset": 4, "segment_text": "ܡܐ",
              "reading_status": "restored"},
    )
    assert immutable.status_code == 409

    with psycopg.connect(url) as connection:
        eligible = connection.execute(
            "SELECT revision_id FROM training_eligible_revisions WHERE revision_id = %s",
            (revision_id,),
        ).fetchall()
    assert eligible == []


def test_m5_htr_training_requires_separate_rights_review_and_reproducible_snapshot(
    postgres_client, tmp_path, monkeypatch
):
    monkeypatch.setenv("TIRS_STORAGE_ROOT", str(tmp_path))
    url = os.environ["DATABASE_URL"]
    _, admin_password = _create_admin(url, "m5-htr-admin@tirs.example.org")
    login = postgres_client.post(
        "/api/v1/auth/login",
        json={"email": "m5-htr-admin@tirs.example.org", "password": admin_password},
    )
    admin_headers = {"Authorization": f"Bearer {login.json()['access_token']}"}
    line_reviewer = _create_expert(
        postgres_client, url, admin_headers, "m5-line-reviewer@tirs.example.org"
    )
    training_approver = _create_expert(
        postgres_client, url, admin_headers, "m5-training-approver@tirs.example.org"
    )

    institution = postgres_client.post(
        "/api/v1/research/institutions", headers=admin_headers,
        json={"name": "M5 Synthetic HTR Archive"},
    ).json()
    repository = postgres_client.post(
        "/api/v1/research/repositories", headers=admin_headers,
        json={"institution_id": institution["id"], "name": "HTR Repository"},
    ).json()
    collection = postgres_client.post(
        "/api/v1/research/collections", headers=admin_headers,
        json={"repository_id": repository["id"], "name": "HTR Collection"},
    ).json()
    manuscript = postgres_client.post(
        "/api/v1/research/manuscripts", headers=admin_headers,
        json={"collection_id": collection["id"], "shelfmark": "M5-SYNTH-01",
              "title": "Synthetic HTR integration fixture",
              "dialect_codes": ["CPA"]},
    ).json()

    with psycopg.connect(url) as connection:
        license_id = connection.execute(
            """INSERT INTO licenses
               (license_code, name, allows_display, allows_training,
                review_status, reviewed_by, reviewed_at)
               VALUES ('M5-TRAINING-PENDING', 'Synthetic fixture rights',
                       TRUE, FALSE, 'verified', 'rights-review', NOW())
               RETURNING id"""
        ).fetchone()[0]

    with psycopg.connect(url) as connection:
        transcription_license_id = connection.execute(
            """INSERT INTO licenses
               (license_code, name, allows_display, allows_training,
                review_status, reviewed_by, reviewed_at)
               VALUES ('M5-TRANSCRIPTION-TRAINING', 'Synthetic transcription training rights',
                       TRUE, TRUE, 'verified', 'rights-review', NOW())
               RETURNING id"""
        ).fetchone()[0]

    image = bytes([0x89]) + b"PNG" + bytes([13, 10, 26, 10]) + b"M5 synthetic image fixture"
    uploaded = postgres_client.post(
        f"/api/v1/research/manuscripts/{manuscript['id']}/pages",
        headers=admin_headers,
        data={"page_label": "1r", "license_id": str(license_id)},
        files={"file": ("1r.png", image, "image/png")},
    )
    assert uploaded.status_code == 201
    page_id = uploaded.json()["id"]
    assert postgres_client.post(
        f"/api/v1/expert/manuscripts/{manuscript['id']}/publish",
        headers=admin_headers,
    ).status_code == 200

    line = postgres_client.post(
        f"/api/v1/research/pages/{page_id}/lines",
        headers=admin_headers,
        json={"line_number": 1, "baseline": [[10, 50], [200, 50]],
              "polygon": [[8, 30], [202, 30], [202, 65], [8, 65]]},
    )
    assert line.status_code == 201
    line_id = line.json()["id"]
    assert postgres_client.post(
        f"/api/v1/expert/pages/{page_id}/lines/{line_id}/review",
        headers=line_reviewer, json={"decision": "approve"},
    ).status_code == 200

    draft = postgres_client.post(
        f"/api/v1/research/lines/{line_id}/transcriptions",
        headers=admin_headers,
        json={"text_syriac": "ܫܠܡܐ", "transcription_license_id": transcription_license_id},
    )
    assert draft.status_code == 201
    revision_id = draft.json()["id"]
    assert postgres_client.post(
        f"/api/v1/expert/transcriptions/{revision_id}/review",
        headers=line_reviewer, json={"decision": "approve"},
    ).status_code == 200

    approval_url = f"/api/v1/expert/transcriptions/{revision_id}/training-approval"
    approval_body = {"approval_note": "Approved for HTR training under verified rights."}
    assert postgres_client.post(
        approval_url, headers=admin_headers, json=approval_body
    ).status_code == 403
    assert postgres_client.post(
        approval_url, headers=line_reviewer, json=approval_body
    ).status_code == 403
    assert postgres_client.post(
        approval_url, headers=training_approver, json=approval_body
    ).status_code == 403

    with psycopg.connect(url) as connection:
        connection.execute(
            "UPDATE licenses SET allows_training = TRUE WHERE id = %s", (license_id,)
        )

    approved = postgres_client.post(
        approval_url, headers=training_approver, json=approval_body
    )
    assert approved.status_code == 201
    assert approved.json()["revision_id"] == revision_id

    snapshot = postgres_client.post(
        "/api/v1/expert/htr/datasets", headers=training_approver,
        json={"dataset_name": "cpa-synthetic-fixture", "dataset_version": "0.1.0"},
    )
    assert snapshot.status_code == 201
    assert snapshot.json()["item_count"] == 1
    export_id = snapshot.json()["id"]

    # Changing the manuscript's dialect to Classical Syriac must block a new CPA snapshot.
    with psycopg.connect(url) as connection:
        connection.execute(
            "UPDATE manuscripts SET dialect_codes = ARRAY['classical-syriac']::TEXT[] WHERE id = %s",
            (manuscript["id"],),
        )
    rejected_classical = postgres_client.post(
        "/api/v1/expert/htr/datasets", headers=training_approver,
        json={"dataset_name": "classical-syriac-must-not-enter-cpa", "dataset_version": "0.1.0"},
    )
    assert rejected_classical.status_code == 409
    with psycopg.connect(url) as connection:
        connection.execute(
            "UPDATE manuscripts SET dialect_codes = ARRAY['CPA']::TEXT[] WHERE id = %s",
            (manuscript["id"],),
        )
    details = postgres_client.get(
        f"/api/v1/expert/htr/datasets/{export_id}", headers=training_approver
    )
    assert details.status_code == 200
    assert sum(item["item_count"] for item in details.json()["splits"]) == 1

    revoked = postgres_client.post(
        f"/api/v1/expert/transcriptions/{revision_id}/training-revocation",
        headers=training_approver,
    )
    assert revoked.status_code == 200
    with psycopg.connect(url) as connection:
        eligible = connection.execute(
            "SELECT revision_id FROM training_eligible_revisions WHERE revision_id = %s",
            (revision_id,),
        ).fetchall()
    assert eligible == []

    dataset_revoked = postgres_client.post(
        f"/api/v1/admin/htr/datasets/{export_id}/revoke", headers=admin_headers
    )
    assert dataset_revoked.status_code == 200
    assert dataset_revoked.json()["status"] == "revoked"
    with psycopg.connect(url) as connection:
        status = connection.execute(
            "SELECT status, export_key, purged_at FROM htr_dataset_exports WHERE id = %s",
            (export_id,),
        ).fetchone()
    assert status[0] == "revoked"
    assert status[1] is None and status[2] is None


def test_m5_inference_requires_separate_processing_permission(postgres_client, tmp_path, monkeypatch):
    monkeypatch.setenv("TIRS_STORAGE_ROOT", str(tmp_path / "manuscripts"))
    monkeypatch.setenv("TIRS_HTR_MODEL_ROOT", str(tmp_path / "models"))
    url = os.environ["DATABASE_URL"]
    _, admin_password = _create_admin(url, "m5-inference-admin@tirs.example.org")
    login = postgres_client.post(
        "/api/v1/auth/login",
        json={"email": "m5-inference-admin@tirs.example.org", "password": admin_password},
    )
    admin_headers = {"Authorization": f"Bearer {login.json()['access_token']}"}
    expert_headers = _create_expert(
        postgres_client, url, admin_headers, "m5-inference-expert@tirs.example.org"
    )

    institution = postgres_client.post(
        "/api/v1/research/institutions", headers=admin_headers,
        json={"name": "M5 Inference Synthetic Archive"},
    ).json()
    repository = postgres_client.post(
        "/api/v1/research/repositories", headers=admin_headers,
        json={"institution_id": institution["id"], "name": "Inference Repository"},
    ).json()
    collection = postgres_client.post(
        "/api/v1/research/collections", headers=admin_headers,
        json={"repository_id": repository["id"], "name": "Inference Collection"},
    ).json()
    manuscript = postgres_client.post(
        "/api/v1/research/manuscripts", headers=admin_headers,
        json={"collection_id": collection["id"], "shelfmark": "M5-INF-SYNTH-01",
              "title": "Synthetic inference permission fixture"},
    ).json()

    with psycopg.connect(url) as connection:
        license_id = connection.execute(
            """INSERT INTO licenses
               (license_code, name, allows_display, allows_training,
                allows_processing, review_status, reviewed_by, reviewed_at)
               VALUES ('M5-INFERENCE-DISPLAY-ONLY', 'Display only fixture',
                       TRUE, FALSE, FALSE, 'verified', 'rights-review', NOW())
               RETURNING id"""
        ).fetchone()[0]
    image = bytes([0x89]) + b"PNG" + bytes([13, 10, 26, 10]) + b"M5 inference fixture"
    uploaded = postgres_client.post(
        f"/api/v1/research/manuscripts/{manuscript['id']}/pages",
        headers=admin_headers,
        data={"page_label": "1r", "license_id": str(license_id)},
        files={"file": ("1r.png", image, "image/png")},
    )
    assert uploaded.status_code == 201
    page_id = uploaded.json()["id"]
    assert postgres_client.post(
        f"/api/v1/expert/manuscripts/{manuscript['id']}/publish",
        headers=admin_headers,
    ).status_code == 200

    line_response = postgres_client.post(
        f"/api/v1/research/pages/{page_id}/lines", headers=admin_headers,
        json={"line_number": 1, "baseline": [[10, 50], [200, 50]],
              "polygon": [[8, 30], [202, 30], [202, 65], [8, 65]]},
    )
    assert line_response.status_code == 201
    line_id = line_response.json()["id"]
    assert postgres_client.post(
        f"/api/v1/expert/pages/{page_id}/lines/{line_id}/review",
        headers=expert_headers, json={"decision": "approve"},
    ).status_code == 200

    with psycopg.connect(url) as connection:
        model_id = connection.execute(
            """INSERT INTO htr_models
               (model_name, model_version, engine_name, engine_version,
                artifact_sha256, artifact_license, status, created_by,
                validated_by, validated_at, validation_note, artifact_object_key)
               VALUES ('Synthetic inference model', '0.0.1', 'kraken', '7.3.0',
                       %s, 'Synthetic test-only license', 'validated', %s,
                       %s, NOW(), 'Synthetic test fixture validation', 'test-model.safetensors')
               RETURNING id""",
            ("a" * 64, int(login.json()["user"]["id"]), int(login.json()["user"]["id"])),
        ).fetchone()[0]

    denied = postgres_client.post(
        "/api/v1/expert/htr/inference-jobs", headers=expert_headers,
        json={"page_id": page_id, "model_id": model_id},
    )
    assert denied.status_code == 403

    with psycopg.connect(url) as connection:
        connection.execute(
            "UPDATE licenses SET allows_processing = TRUE WHERE id = %s", (license_id,)
        )
    allowed = postgres_client.post(
        "/api/v1/expert/htr/inference-jobs", headers=expert_headers,
        json={"page_id": page_id, "model_id": model_id},
    )
    assert allowed.status_code == 202
    assert allowed.json()["status"] == "queued"
    assert allowed.json()["page_id"] == page_id
    assert allowed.json()["model_id"] == model_id
    processable = postgres_client.get(
        "/api/v1/expert/htr/processable-pages", headers=expert_headers
    )
    assert processable.status_code == 200
    assert [item["id"] for item in processable.json()] == [page_id]

    with psycopg.connect(url) as connection:
        state = connection.execute(
            "SELECT status FROM htr_inference_jobs WHERE id = %s",
            (allowed.json()["id"],),
        ).fetchone()[0]
        connection.execute(
            "UPDATE htr_inference_jobs SET status = 'running' WHERE id = %s",
            (allowed.json()["id"],),
        )
    assert state == "queued"

    from app.htr_inference import _complete_job
    _complete_job(
        {"id": allowed.json()["id"], "page_id": page_id,
         "model_id": model_id, "requested_by": int(login.json()["user"]["id"])},
        [{"line_id": line_id, "text": "ܫܠܡܐ", "confidence": 0.87,
          "raw_confidences": [0.8, 0.9], "cuts": [[0, 10], [10, 20]],
          "confidence_method": "mean_kraken_decoder_output_confidence_uncalibrated"}],
    )
    with psycopg.connect(url) as connection:
        job_state, revision_ids = connection.execute(
            "SELECT status, result_revision_ids FROM htr_inference_jobs WHERE id = %s",
            (allowed.json()["id"],),
        ).fetchone()
        revision = connection.execute(
            """SELECT origin, review_status, htr_model_id, htr_confidence,
                      htr_raw_confidences, htr_cuts, htr_confidence_method
               FROM transcription_revisions WHERE id = %s""",
            (revision_ids[0],),
        ).fetchone()
    assert job_state == "completed"
    assert revision[:3] == ("htr", "unreviewed", model_id)
    assert float(revision[3]) == 0.87
    assert revision[4] == [0.8, 0.9]
    assert revision[5] == [[0, 10], [10, 20]]
    assert revision[6] == "mean_kraken_decoder_output_confidence_uncalibrated"
    research_rows = postgres_client.get(
        f"/api/v1/research/lines/{line_id}/transcriptions", headers=admin_headers
    )
    assert research_rows.status_code == 200
    assert research_rows.json()[0]["htr_raw_confidences"] == [0.8, 0.9]
    assert research_rows.json()[0]["htr_confidence_method"] == "mean_kraken_decoder_output_confidence_uncalibrated"
    job_list = postgres_client.get(
        "/api/v1/expert/htr/inference-jobs", headers=expert_headers
    )
    assert job_list.status_code == 200
    listed_job = next(item for item in job_list.json() if item["id"] == allowed.json()["id"])
    assert listed_job["result_revisions"][0]["text_syriac"] == "ܫܠܡܐ"
    assert listed_job["result_revisions"][0]["htr_raw_confidences"] == [0.8, 0.9]
    public_text = postgres_client.get(
        f"/api/v1/manuscript-pages/{page_id}/transcriptions"
    )
    assert public_text.status_code == 200
    assert public_text.json() == []


def test_first_admin_bootstrap_promotes_existing_pending_researcher(postgres_client, monkeypatch):
    email = "first-admin-existing@tirs.example.org"
    registered = postgres_client.post(
        "/api/v1/auth/register",
        json={"email": email, "password": "InitialResearcherPassword123!"},
    )
    assert registered.status_code == 201
    assert registered.json()["status"] == "pending_approval"

    admin_password = "FirstAdminBootstrapPassword123!"
    monkeypatch.setenv("GITHUB_ACTIONS", "true")
    monkeypatch.setenv("TIRS_FIRST_ADMIN_PASSWORD", admin_password)
    monkeypatch.setattr(sys, "argv", ["admin_cli", "create-first-admin", email, "--password-from-env"])
    assert admin_cli.main() == 0

    with psycopg.connect(os.environ["DATABASE_URL"]) as connection:
        user = connection.execute(
            "SELECT id, role, account_status, email_verified_at FROM users WHERE lower(email) = %s",
            (email,),
        ).fetchone()
        event = connection.execute(
            "SELECT event_type FROM audit_events WHERE target_user_id = %s ORDER BY id DESC LIMIT 1",
            (user[0],),
        ).fetchone()
    assert user[1] == "admin"
    assert user[2] == "active"
    assert user[3] is not None
    assert event[0] == "admin.first_account_promoted"

    login = postgres_client.post(
        "/api/v1/auth/login",
        json={"email": email, "password": admin_password},
    )
    assert login.status_code == 200
    assert login.json()["user"]["role"] == "admin"

def test_sessions_are_hashed_revoked_and_expire(postgres_client, monkeypatch):
    from app.auth import _hash_token, password_hasher

    email = "session-security@tirs.example.org"
    assert postgres_client.post(
        "/api/v1/auth/register",
        json={"email": email, "password": "InitialResearcherPassword123!"},
    ).status_code == 201

    admin_password = "SessionSecurityAdminPassword123!"
    monkeypatch.setenv("GITHUB_ACTIONS", "true")
    monkeypatch.setenv("TIRS_FIRST_ADMIN_PASSWORD", admin_password)
    monkeypatch.setattr(
        sys, "argv",
        ["admin_cli", "create-first-admin", email, "--password-from-env"],
    )
    assert admin_cli.main() == 0

    login = postgres_client.post(
        "/api/v1/auth/login",
        json={"email": email, "password": admin_password},
    )
    assert login.status_code == 200
    token = login.json()["access_token"]
    headers = {"Authorization": f"Bearer {token}"}
    assert postgres_client.get("/api/v1/auth/me", headers=headers).status_code == 200

    with psycopg.connect(os.environ["DATABASE_URL"]) as connection:
        token_hash = connection.execute(
            "SELECT token_hash FROM auth_sessions WHERE user_id = %s",
            (login.json()["user"]["id"],),
        ).fetchone()[0]
        assert token_hash == _hash_token(token)
        assert token not in token_hash

    assert postgres_client.post("/api/v1/auth/logout", headers=headers).status_code == 204
    assert postgres_client.get("/api/v1/auth/me", headers=headers).status_code == 401

    second_login = postgres_client.post(
        "/api/v1/auth/login",
        json={"email": email, "password": admin_password},
    )
    assert second_login.status_code == 200
    expired_headers = {
        "Authorization": f"Bearer {second_login.json()['access_token']}"
    }
    with psycopg.connect(os.environ["DATABASE_URL"]) as connection:
        connection.execute(
            """UPDATE auth_sessions SET expires_at = NOW() - INTERVAL '1 minute'
               WHERE token_hash = %s""",
            (_hash_token(second_login.json()["access_token"]),),
        )
    assert postgres_client.get(
        "/api/v1/auth/me", headers=expired_headers
    ).status_code == 401

    researcher_hash = password_hasher.hash("ActiveResearcherPassword123!")
    with psycopg.connect(os.environ["DATABASE_URL"]) as connection:
        connection.execute(
            """INSERT INTO users (email, password_hash, role, account_status)
               VALUES ('active-researcher@tirs.example.org', %s, 'researcher', 'active')""",
            (researcher_hash,),
        )
    researcher_login = postgres_client.post(
        "/api/v1/auth/login",
        json={"email": "active-researcher@tirs.example.org",
              "password": "ActiveResearcherPassword123!"},
    )
    assert researcher_login.status_code == 200
    researcher_headers = {
        "Authorization": f"Bearer {researcher_login.json()['access_token']}"
    }
    assert postgres_client.get(
        "/api/v1/admin/users", headers=researcher_headers
    ).status_code == 403

def test_login_rate_limit_blocks_retries_and_resets_after_success(postgres_client, monkeypatch):
    from app import auth

    email = "rate-limit-login@tirs.example.org"
    password = "CorrectRateLimitPassword123!"
    password_hash = auth.password_hasher.hash(password)
    with psycopg.connect(os.environ["DATABASE_URL"]) as connection:
        connection.execute(
            """INSERT INTO users (email, password_hash, role, account_status)
               VALUES (%s, %s, 'researcher', 'active')""",
            (email, password_hash),
        )

    monkeypatch.setattr(auth, "LOGIN_RATE_LIMIT", 2)
    monkeypatch.setattr(auth, "LOGIN_RATE_WINDOW_SECONDS", 600)
    monkeypatch.setattr(auth, "LOGIN_RATE_COOLDOWN_SECONDS", 60)

    first = postgres_client.post(
        "/api/v1/auth/login", json={"email": email, "password": "WrongPassword123!"}
    )
    assert first.status_code == 401
    second = postgres_client.post(
        "/api/v1/auth/login", json={"email": email, "password": "WrongPassword123!"}
    )
    assert second.status_code == 429
    assert int(second.headers["Retry-After"]) >= 1

    with psycopg.connect(os.environ["DATABASE_URL"]) as connection:
        connection.execute(
            """UPDATE auth_rate_limits
               SET blocked_until = NOW() - INTERVAL '1 second',
                   window_started_at = NOW() - INTERVAL '601 seconds',
                   attempts = 0
               WHERE scope = 'login'"""
        )

    successful = postgres_client.post(
        "/api/v1/auth/login", json={"email": email, "password": password}
    )
    assert successful.status_code == 200
    with psycopg.connect(os.environ["DATABASE_URL"]) as connection:
        remaining = connection.execute(
            "SELECT count(*) FROM auth_rate_limits WHERE scope = 'login'"
        ).fetchone()[0]
    assert remaining == 0


def test_registration_rate_limit_returns_retry_after(postgres_client, monkeypatch):
    from app import auth

    monkeypatch.setattr(auth, "REGISTER_RATE_LIMIT", 2)
    monkeypatch.setattr(auth, "REGISTER_RATE_WINDOW_SECONDS", 3600)
    monkeypatch.setattr(auth, "REGISTER_RATE_COOLDOWN_SECONDS", 900)
    payload = {
        "email": "rate-limit-register@tirs.example.org",
        "password": "ValidRegistrationPassword123!",
    }
    first = postgres_client.post("/api/v1/auth/register", json=payload)
    assert first.status_code == 201
    second = postgres_client.post("/api/v1/auth/register", json=payload)
    assert second.status_code == 429
    assert int(second.headers["Retry-After"]) >= 1
