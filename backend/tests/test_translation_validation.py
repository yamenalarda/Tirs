from app.translation_contract import build_grounded_translation_request
from app.translation_validation import validate_grounded_translation_candidate


def request_context():
    import hashlib
    source = "ܫܠܡܐ ܥܡܟ"
    return {
        "revision": {"id": 42, "text_syriac": source},
        "source_text_sha256": hashlib.sha256(source.encode("utf-8")).hexdigest(),
        "dictionary_candidates": [{"dictionary_sense_id": 7, "lemma": "ܫܠܡܐ", "gloss": "peace"}],
        "reading_annotations": [{"id": 9, "reading_status": "uncertain"}],
        "generation_performed": False,
    }


def candidate(request):
    return {
        "prompt_version": request["prompt_version"],
        "target_language": request["target_language"],
        "source_text_sha256": request["source_text_sha256"],
        "translation": "Peace be with you",
        "segments": [{
            "source_quote": "ܫܠܡܐ",
            "translation": "Peace",
            "evidence_refs": [{"type": "dictionary_sense", "id": 7}],
            "certainty": "clear",
            "notes": "",
        }],
        "overall_uncertainties": [],
    }


def build_request():
    return build_grounded_translation_request(request_context(), "English")


def test_accepts_structurally_valid_candidate_with_exact_quote_and_known_evidence():
    request = build_request()
    result = validate_grounded_translation_candidate(request, candidate(request))
    assert result["valid"] is True
    assert result["errors"] == []
    assert result["persisted"] is False
    assert result["generation_performed"] is False


def test_rejects_non_contiguous_or_invented_source_quote():
    request = build_request()
    value = candidate(request)
    value["segments"][0]["source_quote"] = "ܫܠܡܐ ܢܘܢ"
    result = validate_grounded_translation_candidate(request, value)
    assert "source_quote_not_found" in {error["code"] for error in result["errors"]}


def test_rejects_unknown_or_wrongly_typed_evidence_ids():
    request = build_request()
    value = candidate(request)
    value["segments"][0]["evidence_refs"] = [{"type": "dictionary_sense", "id": 999}]
    result = validate_grounded_translation_candidate(request, value)
    assert "unknown_evidence_id" in {error["code"] for error in result["errors"]}


def test_rejects_source_hash_and_target_language_mismatch():
    request = build_request()
    value = candidate(request)
    value["source_text_sha256"] = "0" * 64
    value["target_language"] = "French"
    codes = {error["code"] for error in validate_grounded_translation_candidate(request, value)["errors"]}
    assert {"source_hash_mismatch", "target_language_mismatch"} <= codes


def test_rejects_uncertainty_without_explanation_and_missing_evidence():
    request = build_request()
    value = candidate(request)
    value["segments"][0]["certainty"] = "uncertain"
    value["segments"][0]["notes"] = ""
    value["segments"][0]["evidence_refs"] = []
    codes = {error["code"] for error in validate_grounded_translation_candidate(request, value)["errors"]}
    assert {"uncertainty_without_note", "evidence_required"} <= codes


def test_rejects_unexpected_fields_and_wrong_types():
    request = build_request()
    value = candidate(request)
    value["unexpected"] = True
    value["segments"][0]["certainty"] = "maybe"
    codes = {error["code"] for error in validate_grounded_translation_candidate(request, value)["errors"]}
    assert {"unexpected_field", "invalid_certainty"} <= codes


def test_malformed_nested_values_return_validation_errors_not_exceptions():
    request = build_request()
    value = candidate(request)
    value["segments"][0]["certainty"] = ["clear"]
    value["segments"][0]["evidence_refs"] = [{"type": ["dictionary_sense"], "id": 7}]
    result = validate_grounded_translation_candidate(request, value)
    assert result["valid"] is False
    assert {"invalid_certainty", "invalid_evidence_type"} <= {error["code"] for error in result["errors"]}
