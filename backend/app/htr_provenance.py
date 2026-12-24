"""Canonical source snapshot hashing shared by HTR approval and worker boundaries."""
from __future__ import annotations

import hashlib
import json
from typing import Any


def approval_snapshot_sha256(revision: dict[str, Any]) -> str:
    """Digest exact reviewed text, geometry, image, and both license references."""
    def canonical_geometry(value: Any) -> Any:
        if isinstance(value, str):
            try:
                return json.loads(value)
            except json.JSONDecodeError:
                return value
        return value

    snapshot = {
        "revision_id": revision["id"],
        "revision_number": revision["revision_number"],
        "text_syriac": revision["text_syriac"],
        "page_id": revision["page_id"],
        "page_image_sha256": revision["image_sha256"],
        "page_license_id": revision["license_id"],
        "transcription_license_id": revision["transcription_license_id"],
        "baseline": canonical_geometry(revision["baseline"]),
        "polygon": canonical_geometry(revision["polygon"]),
    }
    payload = json.dumps(snapshot, ensure_ascii=False, sort_keys=True, separators=(",", ":"), default=str)
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()
