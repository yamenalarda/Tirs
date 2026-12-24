from app.htr_metrics import compute_cer_wer


def test_exact_syrian_aramaic_match_preserves_codepoints_and_u0727():
    text = "ܫܠܡܐ ܧ"
    result = compute_cer_wer(text, text)
    assert result["cer"] == 0
    assert result["wer"] == 0
    assert result["character_count"] == len(text)
    assert result["normalization"] == "none"


def test_character_and_word_error_rates_are_reported():
    result = compute_cer_wer("ܫܠܡܐ ܒܝܬܐ", "ܫܠܡܐ ܒܝܬ")
    assert result["character_errors"] == 1
    assert result["word_errors"] == 1
    assert result["cer"] == 1 / len("ܫܠܡܐ ܒܝܬܐ")
    assert result["wer"] == 0.5


def test_normalization_is_explicit_not_implicit():
    decomposed = "a\u0308"
    composed = "ä"
    assert compute_cer_wer(decomposed, composed)["cer"] == 1
    assert compute_cer_wer(decomposed, composed, normalization="NFC")["cer"] == 0


def test_empty_reference_is_reported_as_undefined_when_hypothesis_nonempty():
    result = compute_cer_wer("", "ܫ")
    assert result["cer"] is None
    assert result["wer"] is None


def test_unknown_normalization_is_rejected():
    try:
        compute_cer_wer("ܫ", "ܫ", normalization="auto")
    except ValueError as error:
        assert "Unsupported Unicode normalization" in str(error)
    else:
        raise AssertionError("unsupported normalization must be rejected")
