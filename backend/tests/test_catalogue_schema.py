from __future__ import annotations

import json
from pathlib import Path


def test_manuscript_catalogue_schema_requires_source_and_cpa_scope():
    schema_path = (
        Path(__file__).resolve().parents[2]
        / "data"
        / "catalogue"
        / "manuscript-record.schema.json"
    )
    schema = json.loads(schema_path.read_text(encoding="utf-8"))

    assert set(schema["required"]) >= {
        "manuscript_id", "source", "research_scope", "pages"
    }
    scope = schema["properties"]["research_scope"]["required"]
    assert set(scope) >= {
        "target_language_code", "target_dialect_code", "target_layer_position"
    }
    assert schema["properties"]["research_scope"]["properties"]["target_language_code"]["const"] == "arc"
    assert schema["properties"]["research_scope"]["properties"]["target_dialect_code"]["enum"] == [
        "cpa", "christian-palestinian-aramaic"
    ]
    page = schema["$defs"]["page"]
    assert set(page["required"]) >= {
        "page_id", "sequence", "page_label", "side", "images", "texts"
    }
    image = schema["$defs"]["image"]
    assert set(image["required"]) >= {
        "image_id", "role", "sha256", "media_type", "width_px",
        "height_px", "storage_key",
    }
    text = schema["$defs"]["text_unit"]
    assert set(text["required"]) >= {
        "text_id", "kind", "status", "layer_position", "dialect_code"
    }
    assert text["properties"]["dialect_code"]["enum"] == [
        "cpa", "christian-palestinian-aramaic"
    ]
    assert text["properties"]["kind"]["enum"] == [
        "original_transcription", "diplomatic_transcription",
        "normalized_transcription", "transliteration", "translation",
    ]

def test_seed_catalogue_contains_only_unimaged_source_grounded_cpa_targets():
    catalogue_path = (
        Path(__file__).resolve().parents[2]
        / "data"
        / "catalogue"
        / "manuscripts.jsonl"
    )
    records = [
        json.loads(line)
        for line in catalogue_path.read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]
    assert len(records) == 5
    assert len({record["manuscript_id"] for record in records}) == 5

    page_ids = set()
    page_count = 0
    for record in records:
        assert record["research_scope"]["target_language_code"] == "arc"
        assert record["research_scope"]["target_dialect_code"] == "cpa"
        for page in record["pages"]:
            page_count += 1
            assert page["page_id"] not in page_ids
            page_ids.add(page["page_id"])
            assert page["images"] == []
            assert page["texts"]
            for text_unit in page["texts"]:
                assert text_unit["dialect_code"] == "cpa"
                assert text_unit["status"] == "not_started"
                assert text_unit["content"] is None
    assert page_count == 55
