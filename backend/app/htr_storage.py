"""Private storage helpers for HTR exports and model artifacts."""
from __future__ import annotations

import os
import shutil
from pathlib import Path


def _private_root(env_name: str, default: str) -> Path:
    root = Path(os.environ.get(env_name, default)).expanduser().resolve()
    root.mkdir(parents=True, exist_ok=True)
    return root


def export_root() -> Path:
    return _private_root("TIRS_HTR_EXPORT_ROOT", "/var/lib/tirs/htr/exports")


def model_root() -> Path:
    return _private_root("TIRS_HTR_MODEL_ROOT", "/var/lib/tirs/htr/models")


def training_root() -> Path:
    return _private_root("TIRS_HTR_TRAINING_ROOT", "/var/lib/tirs/htr/training")


def evaluation_root() -> Path:
    return _private_root("TIRS_HTR_EVALUATION_ROOT", "/var/lib/tirs/htr/evaluations")


def _resolve(root: Path, object_key: str) -> Path:
    if not object_key or Path(object_key).is_absolute():
        raise ValueError("Invalid private HTR object key")
    target = (root / object_key).resolve()
    if target == root or not target.is_relative_to(root):
        raise ValueError("HTR object key escapes its private storage root")
    return target


def resolve_export_key(export_key: str) -> Path:
    return _resolve(export_root(), export_key)


def resolve_model_key(model_key: str) -> Path:
    return _resolve(model_root(), model_key)


def resolve_evaluation_key(report_key: str) -> Path:
    return _resolve(evaluation_root(), report_key)


def purge_export(export_key: str) -> None:
    target = resolve_export_key(export_key)
    if target.exists():
        shutil.rmtree(target)


def purge_model(model_key: str) -> None:
    target = resolve_model_key(model_key)
    target.unlink(missing_ok=True)
