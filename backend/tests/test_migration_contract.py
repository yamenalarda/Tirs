from pathlib import Path

MIGRATION = (
    Path(__file__).resolve().parents[1]
    / "migrations"
    / "001_initial_scholarly_schema.sql"
)


def test_manuscript_pages_require_a_license():
    sql = MIGRATION.read_text(encoding="utf-8")
    assert "license_id BIGINT NOT NULL REFERENCES licenses(id)" in sql
    assert "CREATE VIEW displayable_manuscript_pages" in sql
    assert "l.review_status = 'verified'" in sql
    assert "l.allows_display = TRUE" in sql


def test_line_geometry_preserves_baseline_and_polygon():
    sql = MIGRATION.read_text(encoding="utf-8")
    assert "baseline JSONB NOT NULL" in sql
    assert "polygon JSONB NOT NULL" in sql


def test_transcription_annotations_preserve_reading_certainty():
    sql = MIGRATION.read_text(encoding="utf-8")
    assert "reading_status IN ('clear', 'uncertain', 'restored')" in sql


def test_dictionary_candidates_allow_alternatives_but_one_selection():
    sql = MIGRATION.read_text(encoding="utf-8")
    assert "CREATE TABLE word_dictionary_candidates" in sql
    assert "one_selected_dictionary_candidate_per_token" in sql
    assert "WHERE selected = TRUE" in sql


def test_training_requires_expert_approval_and_explicit_license_permission():
    sql = MIGRATION.read_text(encoding="utf-8")
    assert "CREATE TABLE expert_training_approvals" in sql
    assert "CREATE VIEW training_eligible_revisions" in sql
    assert "l.review_status = 'verified'" in sql
    assert "l.allows_training = TRUE" in sql
    assert "tr.review_status = 'reviewed'" in sql


def test_machine_translation_suggestions_keep_provenance():
    sql = MIGRATION.read_text(encoding="utf-8")
    assert "DEFAULT 'unreviewed_suggestion'" in sql
    assert "CREATE TABLE translation_suggestion_sources" in sql


def test_read_api_indexes_are_added_in_a_follow_up_migration():
    migration = (
        Path(__file__).resolve().parents[1]
        / "migrations"
        / "002_read_api_indexes.sql"
    )
    sql = migration.read_text(encoding="utf-8")
    assert "transcription_revisions_reviewed_line_idx" in sql
    assert "transcription_annotations_revision_offset_idx" in sql
    assert "word_dictionary_candidates_revision_token_idx" in sql


def test_verified_catalogue_and_bibliography_seed_migration():
    migration = (
        Path(__file__).resolve().parents[1]
        / "migrations"
        / "003_seed_verified_catalogue_and_bibliography.sql"
    )
    sql = migration.read_text(encoding="utf-8")
    assert "Vat. sir. 19" in sql
    assert "Vat. sir. 628" in sql
    assert "Sinai Syr. 8" in sql
    assert "Sinai Syr. 243" in sql
    assert "CC-BY-4.0-ECF-CPA-2026" in sql
    assert "research_bibliography" in sql
    assert "allows_training" in sql


def test_authentication_migration_enforces_roles_sessions_and_append_only_audit():
    migration = (
        Path(__file__).resolve().parents[1]
        / "migrations"
        / "004_auth_roles_and_audit.sql"
    )
    sql = migration.read_text(encoding="utf-8")
    assert "CREATE TABLE users" in sql
    assert "role IN ('researcher', 'expert', 'admin')" in sql
    assert "account_status IN ('pending', 'active', 'suspended')" in sql
    assert "CREATE TABLE auth_sessions" in sql
    assert "token_hash CHAR(64)" in sql
    assert "CREATE TABLE user_invitations" in sql
    assert "CREATE TABLE audit_events" in sql
    assert "BEFORE UPDATE OR DELETE" in sql
    assert "BEFORE TRUNCATE" in sql
