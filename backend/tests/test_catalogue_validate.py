from __future__ import annotations

import json
from pathlib import Path

import pytest

from app.catalogue_validate import CatalogueValidationError, validate_catalogue


ROOT = Path(__file__).resolve().parents[2]
SEED = ROOT / "data" / "catalogue" / "manuscripts.jsonl"


def _write(path: Path, records: list[dict]) -> None:
    path.write_text(
        "".join(json.dumps(record, ensure_ascii=False) + "\n" for record in records),
        encoding="utf-8",
    )


def _records() -> list[dict]:
    return [json.loads(line) for line in SEED.read_text(encoding="utf-8").splitlines() if line]


def test_catalogue_validator_reports_seed_inventory():
    result = validate_catalogue(SEED)
    assert result == {
        "status": "valid",
        "manuscript_count": 5,
        "page_count": 55,
        "image_count": 0,
        "text_unit_count": 55,
        "pages_without_images": 55,
        "text_units_not_started": 55,
        "dialect_counts": {"cpa": 5},
    }


def test_catalogue_validator_rejects_duplicate_page_sequence(tmp_path: Path):
    records = _records()
    duplicate = json.loads(json.dumps(records[0]))
    duplicate["manuscript_id"] = records[0]["manuscript_id"]
    duplicate["pages"][0]["page_id"] = "different-page-id"
    duplicate["pages"][0]["sequence"] = records[0]["pages"][1]["sequence"]
    records[0]["pages"].append(duplicate["pages"][0])
    manifest = tmp_path / "duplicate-sequence.jsonl"
    _write(manifest, records)

    with pytest.raises(CatalogueValidationError, match="duplicate page sequence"):
        validate_catalogue(manifest)


def test_catalogue_validator_rejects_non_cpa_layer(tmp_path: Path):
    records = _records()
    records[0]["pages"][0]["texts"][0]["dialect_code"] = "classical-syriac"
    manifest = tmp_path / "wrong-dialect.jsonl"
    _write(manifest, records)

    with pytest.raises(CatalogueValidationError, match="classical-syriac"):
        validate_catalogue(manifest)


def test_catalogue_validator_rejects_reviewed_text_without_review_provenance(tmp_path: Path):
    records = _records()
    text_unit = records[0]["pages"][0]["texts"][0]
    text_unit["status"] = "reviewed"
    text_unit["content"] = "ܫܠܡܐ"
    manifest = tmp_path / "unreviewed.jsonl"
    _write(manifest, records)

    with pytest.raises(CatalogueValidationError, match="requires an approved review"):
        validate_catalogue(manifest)


def test_catalogue_validator_rejects_missing_derivation_reference(tmp_path: Path):
    records = _records()
    records[0]["pages"][0]["texts"][0]["based_on_text_id"] = "missing-source-text"
    manifest = tmp_path / "missing-reference.jsonl"
    _write(manifest, records)

    with pytest.raises(CatalogueValidationError, match="based_on_text_id does not exist"):
        validate_catalogue(manifest)
