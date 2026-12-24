"""Private HTR export storage path validation and revocation cleanup."""
from __future__ import annotations

import os
import shutil
from pathlib import Path


def export_root() -> Path:
    root = Path(os.environ.get("TIRS_HTR_EXPORT_ROOT", "/var/lib/tirs/htr/exports")).expanduser().resolve()
    root.mkdir(parents=True, exist_ok=True)
    return root


def resolve_export_key(export_key: str) -> Path:
    if not export_key or Path(export_key).is_absolute():
        raise ValueError("Invalid HTR export key")
    root = export_root()
    target = (root / export_key).resolve()
    if target == root or not target.is_relative_to(root):
        raise ValueError("HTR export key escapes the private export root")
    return target


def purge_export(export_key: str) -> None:
    target = resolve_export_key(export_key)
    if target.exists():
        shutil.rmtree(target)
