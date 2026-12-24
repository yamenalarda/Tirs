"""Pure evaluation tests; no manuscript corpus or model is required."""
import pytest

from app.htr_evaluation import _aggregate, _parse_points


def test_held_out_metrics_are_micro_aggregated_without_unicode_normalization():
    # U+0727 must remain a distinct source code point; normalization is explicit.
    result = _aggregate([
        {"reference": "\u0727\u0710", "hypothesis": "\u0727\u0710"},
        {"reference": "\u0710\u0712", "hypothesis": "\u0710\u0713"},
    ])
    assert result["character_count"] == 4
    assert result["character_errors"] == 1
    assert result["cer"] == pytest.approx(0.25)
    assert result["normalization"] == "none"
    assert result["character_unit"] == "unicode-code-point"


def test_held_out_evaluation_rejects_empty_reference_lines():
    with pytest.raises(ValueError, match="empty_reference_line"):
        _aggregate([{"reference": "", "hypothesis": "predicted"}])


def test_page_xml_points_are_parsed_without_coordinate_reordering():
    assert _parse_points("12,7 20,9 30,15") == [[12, 7], [20, 9], [30, 15]]


def test_page_xml_points_require_at_least_two_points():
    with pytest.raises(ValueError, match="invalid_page_xml_geometry"):
        _parse_points("12,7")
