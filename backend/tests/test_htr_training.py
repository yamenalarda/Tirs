"""Tests for the auditable Kraken training worker's safety invariants."""
import json

import pytest
from pydantic import ValidationError

from app.htr_registry import TrainingJobInput
from app.htr_training import _experiment, _safe_manifest_paths, _verify_export


def test_training_job_restricts_architecture_and_resources():
    with pytest.raises(ValidationError):
        TrainingJobInput(
            dataset_export_id=1, model_name="CPA model", model_version="0.1",
            artifact_license="Private research use", architecture="arbitrary",
            epochs=24, batch_size=8,
        )
    with pytest.raises(ValidationError):
        TrainingJobInput(
            dataset_export_id=1, model_name="CPA model", model_version="0.1",
            artifact_license="Private research use", architecture="vgsl",
            epochs=1000, batch_size=8,
        )


def test_training_experiment_never_uses_held_out_test_split(tmp_path):
    job = {"architecture": "vgsl", "epochs": 24, "batch_size": 8, "seed": 17}
    config = _experiment(job, tmp_path, tmp_path / "train.arrow", tmp_path / "validation.arrow")
    train = config["train"]
    assert train["training_data"] == [str(tmp_path / "train.arrow")]
    assert train["evaluation_data"] == [str(tmp_path / "validation.arrow")]
    assert "test_data" not in train
    assert train["base_dir"] == "R"
    assert train["normalize_whitespace"] is False
    assert "normalization" not in train


def test_training_manifest_rejects_paths_outside_private_export(tmp_path):
    (tmp_path / "train").mkdir()
    (tmp_path / "train/page.xml").write_text("<PcGts/>", encoding="utf-8")
    manifest = {
        "splits": {
            "train": ["train/page.xml"],
            "validation": ["../outside.xml"],
            "test": ["train/page.xml"],
        }
    }
    with pytest.raises(ValueError, match="outside_export"):
        _safe_manifest_paths(tmp_path.resolve(), manifest)


def test_training_manifest_requires_all_three_splits(tmp_path):
    (tmp_path / "train.xml").write_text("<PcGts/>", encoding="utf-8")
    (tmp_path / "val.xml").write_text("<PcGts/>", encoding="utf-8")
    manifest = {"splits": {"train": ["train.xml"], "validation": ["val.xml"], "test": []}}
    with pytest.raises(ValueError, match="empty_test_split"):
        _safe_manifest_paths(tmp_path.resolve(), manifest)


def test_training_verifies_manifest_page_xml_and_image_hashes(tmp_path):
    import hashlib

    export = tmp_path / "export"
    export.mkdir()
    splits = {"train": [], "validation": [], "test": []}
    items = []
    for index, split in enumerate(("train", "validation", "test"), start=1):
        folder = export / split
        folder.mkdir()
        image_name = f"page_{index}.png"
        image_bytes = f"synthetic-image-{index}".encode()
        (folder / image_name).write_bytes(image_bytes)
        xml_name = f"page_{index}.xml"
        xml_bytes = (
            '<PcGts xmlns="http://schema.primaresearch.org/PAGE/gts/pagecontent/2019-07-15">'
            f'<Page imageFilename="{image_name}" imageWidth="10" imageHeight="10"/>'
            '</PcGts>'
        ).encode()
        (folder / xml_name).write_bytes(xml_bytes)
        relative = f"{split}/{xml_name}"
        splits[split].append(relative)
        items.append({
            "page_xml": relative,
            "page_xml_sha256": hashlib.sha256(xml_bytes).hexdigest(),
            "image_sha256": hashlib.sha256(image_bytes).hexdigest(),
            "split": split,
            "manuscript_id": index,
            "line_count": 1,
        })
    (export / "DATA_RIGHTS.txt").write_text("PRIVATE", encoding="utf-8")
    manifest = {
        "export_id": 9, "text_direction": "right-to-left",
        "item_count": 3, "page_count": 3, "splits": splits, "items": items,
    }
    manifest_bytes = json.dumps(manifest, sort_keys=True).encode()
    (export / "manifest.json").write_bytes(manifest_bytes)
    job = {
        "dataset_export_id": 9, "item_count": 3,
        "manifest_sha256": hashlib.sha256(manifest_bytes).hexdigest(),
    }
    loaded, paths = _verify_export(job, export.resolve())
    assert loaded["page_count"] == 3
    assert len(paths["train"]) == len(paths["validation"]) == len(paths["test"]) == 1

    (export / "validation/page_2.png").write_bytes(b"tampered")
    with pytest.raises(ValueError, match="page_image_integrity_failure"):
        _verify_export(job, export.resolve())
