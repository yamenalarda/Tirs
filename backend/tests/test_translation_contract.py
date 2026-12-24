from app.translation_contract import PROMPT_VERSION, RESPONSE_SCHEMA, build_grounded_translation_request


def context():
    return {
        "revision": {"id": 42, "text_syriac": "ܫܠܡܐ ܥܡܟ"},
        "source_text_sha256": "a" * 64,
        "dictionary_candidates": [{"dictionary_sense_id": 7, "lemma": "ܫܠܡܐ", "gloss": "peace"}],
        "reading_annotations": [{"id": 9, "reading_status": "uncertain"}],
        "generation_performed": False,
    }


def test_request_is_versioned_and_preserves_exact_source():
    request = build_grounded_translation_request(context(), "English")
    assert request["prompt_version"] == PROMPT_VERSION
    assert request["input"]["source_text"] == "ܫܠܡܐ ܥܡܟ"
    assert request["source_text_sha256"] == "a" * 64
    assert request["generation_performed"] is False


def test_output_schema_requires_evidence_and_uncertainty():
    schema = RESPONSE_SCHEMA["properties"]["segments"]["items"]
    assert "evidence_refs" in schema["required"]
    assert schema["properties"]["certainty"]["enum"] == ["clear", "uncertain"]
    assert schema["additionalProperties"] is False


def test_request_rejects_generated_context():
    value = context()
    value["generation_performed"] = True
    try:
        build_grounded_translation_request(value, "English")
    except ValueError as exc:
        assert "non-generative" in str(exc)
    else:
        raise AssertionError("generated context must be rejected")


def test_request_requires_source_hash():
    value = context()
    value["source_text_sha256"] = None
    try:
        build_grounded_translation_request(value, "English")
    except ValueError as exc:
        assert "SHA-256" in str(exc)
    else:
        raise AssertionError("missing source hash must be rejected")
