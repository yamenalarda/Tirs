from __future__ import annotations

import hashlib
import json
from pathlib import Path

import pytest

from app.corpus_prepare import (
    CorpusValidationError,
    load_records,
    manuscript_splits,
    prepare_corpus,
    validate_records,
)


PNG = b"\x89PNG\r\n\x1a\n" + b"tirs-test-image"


def _record(tmp_path: Path, *, record_id: str = "r1", manuscript_id: str = "m1",
            page_id: str = "p1", line_id: str = "l1", image_path: str = "page.png",
            text: str = "ܫܠܡܐ") -> dict:
    image = tmp_path / image_path
    image.parent.mkdir(parents=True, exist_ok=True)
    image.write_bytes(PNG)
    return {
        "record_id": record_id,
        "source_id": "source-test",
        "manuscript_id": manuscript_id,
        "page_id": page_id,
        "line_id": line_id,
        "line_number": 1,
        "image_path": image_path,
        "image_sha256": hashlib.sha256(PNG).hexdigest(),
        "text_syriac": text,
        "baseline": [[1, 8], [90, 8]],
        "polygon": [[1, 1], [95, 1], [95, 12], [1, 12]],
        "language_code": "arc",
        "script_code": "estrangela",
        "dialect_code": "cpa",
    }


def _write_manifest(path: Path, records: list[dict]) -> None:
    path.write_text("".join(json.dumps(row, ensure_ascii=False) + "\n" for row in records), encoding="utf-8")


def test_load_and_validate_preserves_syrian_unicode_and_metadata(tmp_path: Path):
    record = _record(tmp_path, text="ܐܒܓܕܗܘܙܚܛܝܟܠܡܢܣܥܦܨܩܪܫܬ")
    manifest = tmp_path / "input.jsonl"
    _write_manifest(manifest, [record])
    loaded = load_records(manifest)
    result = validate_records(loaded, tmp_path)
    assert loaded[0]["text_syriac"] == record["text_syriac"]
    assert result["record_count"] == 1
    assert result["unique_image_count"] == 1


def test_duplicate_record_and_line_ids_are_rejected(tmp_path: Path):
    first = _record(tmp_path)
    second = _record(tmp_path, record_id="r2", page_id="p2", line_id="l1")
    manifest = tmp_path / "input.jsonl"
    _write_manifest(manifest, [first, second])
    with pytest.raises(CorpusValidationError, match="duplicate line_id"):
        load_records(manifest)


def test_missing_syriac_text_is_rejected(tmp_path: Path):
    manifest = tmp_path / "input.jsonl"
    _write_manifest(manifest, [_record(tmp_path, text="Latin only")])
    with pytest.raises(CorpusValidationError, match="Syriac Unicode"):
        load_records(manifest)


def test_image_hash_mismatch_is_rejected(tmp_path: Path):
    record = _record(tmp_path)
    record["image_sha256"] = "0" * 64
    manifest = tmp_path / "input.jsonl"
    _write_manifest(manifest, [record])
    with pytest.raises(CorpusValidationError, match="checksum mismatch"):
        validate_records(load_records(manifest), tmp_path)


def test_path_traversal_is_rejected(tmp_path: Path):
    record = _record(tmp_path, image_path="../outside.png")
    manifest = tmp_path / "input.jsonl"
    _write_manifest(manifest, [record])
    with pytest.raises(CorpusValidationError, match="escapes"):
        validate_records(load_records(manifest), tmp_path / "assets")


def test_inconsistent_page_image_mapping_is_rejected(tmp_path: Path):
    first = _record(tmp_path, record_id="r1", line_id="l1")
    second = _record(tmp_path, record_id="r2", line_id="l2", image_path="other.png")
    second["line_number"] = 2
    manifest = tmp_path / "input.jsonl"
    _write_manifest(manifest, [first, second])
    with pytest.raises(CorpusValidationError, match="inconsistent image metadata"):
        load_records(manifest)


def test_manuscript_split_is_deterministic_and_disjoint():
    ids = {f"manuscript-{index}" for index in range(30)}
    first = manuscript_splits(ids, "fixed-seed")
    second = manuscript_splits(ids, "fixed-seed")
    assert first == second
    assert set(first.values()) == {"train", "validation", "test"}
    assert len(first) == len(ids)


def test_small_corpus_is_left_unassigned():
    assert set(manuscript_splits({"m1", "m2"}).values()) == {"unassigned"}


def test_prepare_writes_manifest_and_deduplicates_images(tmp_path: Path):
    assets = tmp_path / "assets"
    assets.mkdir()
    first = _record(assets, record_id="r1", manuscript_id="m1", page_id="p1", line_id="l1")
    second = _record(assets, record_id="r2", manuscript_id="m2", page_id="p2", line_id="l2")
    third = _record(assets, record_id="r3", manuscript_id="m3", page_id="p3", line_id="l3")
    # All records intentionally reference identical image bytes; package stores one copy.
    manifest = tmp_path / "input.jsonl"
    _write_manifest(manifest, [first, second, third])
    output = tmp_path / "prepared"
    result = prepare_corpus(manifest, assets, output, "test-seed")
    rows = [json.loads(line) for line in (output / "records.jsonl").read_text(encoding="utf-8").splitlines()]
    assert result["record_count"] == 3
    assert result["image_files"] == 1
    assert len({row["split"] for row in rows}) == 3
    assert all(row["text_syriac_original"] == row["text_syriac"] for row in rows)
    assert (output / "dataset-manifest.sha256").is_file()
    assert len(list((output / "images").iterdir())) == 1


def test_prepare_refuses_non_empty_output_directory(tmp_path: Path):
    assets = tmp_path / "assets"
    assets.mkdir()
    record = _record(assets)
    manifest = tmp_path / "input.jsonl"
    _write_manifest(manifest, [record])
    output = tmp_path / "prepared"
    output.mkdir()
    (output / "keep.txt").write_text("keep", encoding="utf-8")
    with pytest.raises(FileExistsError):
        prepare_corpus(manifest, assets, output)
    assert (output / "keep.txt").read_text(encoding="utf-8") == "keep"


def test_classical_syriac_is_rejected_from_cpa_corpus(tmp_path: Path):
    record = _record(tmp_path)
    record["dialect_code"] = "classical-syriac"
    manifest = tmp_path / "input.jsonl"
    _write_manifest(manifest, [record])
    with pytest.raises(CorpusValidationError, match="Christian Palestinian Aramaic"):
        load_records(manifest)


def test_missing_dialect_code_is_rejected_from_cpa_corpus(tmp_path: Path):
    record = _record(tmp_path)
    record.pop("dialect_code")
    manifest = tmp_path / "input.jsonl"
    _write_manifest(manifest, [record])
    with pytest.raises(CorpusValidationError, match="missing fields.*dialect_code"):
        load_records(manifest)

def test_json_schema_matches_cpa_validator_dialect_gate():
    schema_path = Path(__file__).resolve().parents[2] / "data" / "corpus" / "record.schema.json"
    schema = json.loads(schema_path.read_text(encoding="utf-8"))
    assert "dialect_code" in schema["required"]
    assert schema["properties"]["dialect_code"]["enum"] == [
        "cpa", "christian-palestinian-aramaic"
    ]
    assert schema["properties"]["dialect_code"]["type"] == "string"
