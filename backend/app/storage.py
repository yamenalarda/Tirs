"""Private manuscript-image storage abstraction.

The default implementation stores files outside the web root. Object keys are
server-generated and never derived from user-supplied filenames. Cloud adapters
can implement the same protocol without changing the manuscript API.
"""
from __future__ import annotations

import os
import uuid
from abc import ABC, abstractmethod
from pathlib import Path


class StorageBackend(ABC):
    @abstractmethod
    def put(self, content: bytes, suffix: str) -> str:
        """Persist bytes and return an opaque object key."""

    @abstractmethod
    def resolve(self, object_key: str) -> Path:
        """Resolve an existing object key to a private local path."""

    @abstractmethod
    def delete(self, object_key: str) -> None:
        """Delete an object after a failed database transaction."""


class LocalStorageBackend(StorageBackend):
    def __init__(self, root: str | Path | None = None) -> None:
        configured = root or os.environ.get("TIRS_STORAGE_ROOT", "/var/lib/tirs/private")
        self.root = Path(configured).expanduser().resolve()
        self.root.mkdir(parents=True, exist_ok=True)

    def put(self, content: bytes, suffix: str) -> str:
        safe_suffix = suffix.lower()
        if safe_suffix not in {".jpg", ".jpeg", ".png", ".tif", ".tiff", ".webp"}:
            raise ValueError("Unsupported image suffix")
        object_key = f"manuscripts/{uuid.uuid4().hex}{safe_suffix}"
        target = (self.root / object_key).resolve()
        if not target.is_relative_to(self.root):
            raise ValueError("Invalid object key")
        target.parent.mkdir(parents=True, exist_ok=True)
        # Exclusive creation prevents accidental overwrite, even in the unlikely
        # event of a UUID collision.
        with target.open("xb") as stream:
            stream.write(content)
        return object_key

    def resolve(self, object_key: str) -> Path:
        candidate = (self.root / object_key).resolve()
        if not candidate.is_relative_to(self.root) or candidate == self.root:
            raise ValueError("Invalid object key")
        if not candidate.is_file():
            raise FileNotFoundError("Stored manuscript image not found")
        return candidate

    def delete(self, object_key: str) -> None:
        candidate = (self.root / object_key).resolve()
        if not candidate.is_relative_to(self.root) or candidate == self.root:
            raise ValueError("Invalid object key")
        candidate.unlink(missing_ok=True)


def get_storage_backend() -> StorageBackend:
    """Return the configured storage implementation.

    M4 ships the local private adapter. The factory is the stable seam for
    future S3-compatible or institutional object-storage adapters.
    """
    backend = os.environ.get("TIRS_STORAGE_BACKEND", "local").strip().lower()
    if backend != "local":
        raise RuntimeError(
            f"Storage backend '{backend}' is not installed; configure 'local' "
            "or add a compatible adapter."
        )
    return LocalStorageBackend()
