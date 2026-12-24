"""Input validation and path-safety tests for HTR inference."""
from pathlib import Path

import pytest
from pydantic import ValidationError

from app.htr_registry import InferenceJobInput
from app.htr_inference import _confidence_provenance
from app.htr_storage import model_root, resolve_model_key


def test_inference_job_requires_positive_identifiers():
    with pytest.raises(ValidationError):
        InferenceJobInput(page_id=0, model_id=1)


def test_model_storage_rejects_path_traversal(monkeypatch, tmp_path):
    monkeypatch.setenv("TIRS_HTR_MODEL_ROOT", str(tmp_path / "models"))
    with pytest.raises(ValueError):
        resolve_model_key("../outside.safetensors")


def test_model_storage_resolves_only_under_private_root(monkeypatch, tmp_path):
    monkeypatch.setenv("TIRS_HTR_MODEL_ROOT", str(tmp_path / "models"))
    root = model_root()
    path = resolve_model_key("model.safetensors")
    assert path == (root / "model.safetensors").resolve()
    assert path.is_relative_to(root)


def test_kraken_confidences_are_preserved_as_raw_uncalibrated_values():
    mean, values, method = _confidence_provenance([0.8, 0.9, 1.0])
    assert mean == pytest.approx(0.9)
    assert values == [0.8, 0.9, 1.0]
    assert method == "mean_kraken_decoder_output_confidence_uncalibrated"


@pytest.mark.parametrize("values", [[float("nan")], [float("inf")], [-0.1], [1.1], []])
def test_invalid_kraken_confidences_are_not_persisted(values):
    mean, raw, method = _confidence_provenance(values)
    assert mean is None
    assert raw == []
    assert method is None
