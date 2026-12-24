"""Tests for the auditable Kraken training worker's safety invariants."""
from pathlib import Path

import pytest
from pydantic import ValidationError

from app.htr_registry import TrainingJobInput
from app.htr_training import _experiment, _safe_manifest_paths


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
    manifest = {"splits": {"train": ["train.xml"], "validation": ["val.xml"], "test": []}}
    with pytest.raises(ValueError, match="empty_test_split"):
        _safe_manifest_paths(tmp_path.resolve(), manifest)
