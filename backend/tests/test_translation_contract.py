from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
MIGRATION = ROOT / "migrations" / "016_m8_grounded_translation.sql"
MODULE = ROOT / "app" / "translation.py"


def test_translation_suggestions_bind_to_exact_source_revision():
    sql = MIGRATION.read_text(encoding="utf-8")
    assert "source_text_sha256 CHAR(64)" in sql
    assert "created_by BIGINT REFERENCES users(id)" in sql
    assert "reviewed_by BIGINT REFERENCES users(id)" in sql
    assert "translation_suggestions_source_hash_check" in sql


def test_evidence_links_are_typed_and_point_to_existing_scholarly_records():
    sql = MIGRATION.read_text(encoding="utf-8")
    assert "translation_suggestion_evidence" in sql
    assert "REFERENCES dictionary_entries(id)" in sql
    assert "REFERENCES dictionary_entry_senses(id)" in sql
    assert "REFERENCES transcription_annotations(id)" in sql
    assert "REFERENCES research_bibliography(id)" in sql
    assert "num_nonnulls(dictionary_entry_id, dictionary_sense_id, annotation_id, bibliography_id) = 1" in sql


def test_context_is_read_only_and_does_not_generate_translation():
    source = MODULE.read_text(encoding="utf-8")
    assert '@router.get("/context/{revision_id}")' in source
    assert '"generation_performed": False' in source
    assert "hashlib.sha256(source_text.encode(\"utf-8\")).hexdigest()" in source
    assert "word_dictionary_candidates" in source
    assert "tr.review_status = 'reviewed'" in source


def test_review_endpoint_records_decision_and_checks_source_snapshot():
    source = MODULE.read_text(encoding="utf-8")
    assert '@router.post("/suggestions/{suggestion_id}/review")' in source
    assert "source_text_sha256" in source
    assert "translation.suggestion_reviewed" in source
    assert "cannot review their own suggestion" in source
