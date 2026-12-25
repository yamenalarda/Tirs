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
