"""Input validation and path-safety tests for HTR inference."""
from pathlib import Path

import pytest
from pydantic import ValidationError

from app.htr_registry import InferenceJobInput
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
    path = resolve_model_key("models/model.safetensors")
    assert path == (root / "models/model.safetensors").resolve()
    assert path.is_relative_to(root)
