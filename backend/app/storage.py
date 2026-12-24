"""Provider-neutral private object storage for manuscript media.

The application stores object keys and rights metadata in PostgreSQL; bytes remain
outside the public web root. The local adapter is for development and can be
replaced by an institutional or object-storage adapter without changing callers.
"""
from __future__ import annotations

import hashlib
import os
from dataclasses import dataclass
from pathlib import Path, PurePosixPath
from typing import Protocol


@dataclass(frozen=True)
class StoredObject:
    object_key: str
    sha256: str
    byte_size: int
    content_type: str


class StorageBackend(Protocol):
    provider: str

    def put(self, object_key: str, data: bytes, content_type: str) -> StoredObject: ...
    def read(self, object_key: str) -> bytes: ...
    def delete(self, object_key: str) -> None: ...


class LocalFilesystemStorage:
    """Private filesystem adapter; never exposes files through static HTTP routing."""

    provider = "local"

    def __init__(self, root: str | Path) -> None:
        self.root = Path(root).expanduser().resolve()
        self.root.mkdir(parents=True, exist_ok=True, mode=0o700)
        self.root.chmod(0o700)

    def _path_for(self, object_key: str, *, must_exist: bool = False) -> Path:
        if not object_key or "\\" in object_key:
            raise ValueError("Invalid object key")
        key = PurePosixPath(object_key)
        if key.is_absolute() or any(part in {"", ".", ".."} for part in key.parts):
            raise ValueError("Invalid object key")
        candidate = self.root.joinpath(*key.parts)
        resolved = candidate.resolve(strict=must_exist)
        try:
            resolved.relative_to(self.root)
        except ValueError as exc:
            raise ValueError("Object key escapes storage root") from exc
        return resolved

    def put(self, object_key: str, data: bytes, content_type: str) -> StoredObject:
        if not isinstance(data, bytes) or not data:
            raise ValueError("Object data must be non-empty bytes")
        if not content_type or len(content_type) > 128:
            raise ValueError("A valid content type is required")
        destination = self._path_for(object_key)
        destination.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
        destination.parent.chmod(0o700)
        # Re-resolve after creating directories to detect pre-existing symlinks.
        destination = self._path_for(object_key)
        temporary = destination.with_name(destination.name + ".uploading")
        try:
            descriptor = os.open(temporary, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
            with os.fdopen(descriptor, "wb") as stream:
                stream.write(data)
                stream.flush()
                os.fsync(stream.fileno())
            os.replace(temporary, destination)
        finally:
            if temporary.exists():
                temporary.unlink()
        return StoredObject(
            object_key=object_key,
            sha256=hashlib.sha256(data).hexdigest(),
            byte_size=len(data),
            content_type=content_type,
        )

    def read(self, object_key: str) -> bytes:
        return self._path_for(object_key, must_exist=True).read_bytes()

    def delete(self, object_key: str) -> None:
        path = self._path_for(object_key, must_exist=True)
        path.unlink()


def get_storage_backend() -> StorageBackend:
    """Resolve configured adapter; unsupported providers fail closed."""
    provider = os.environ.get("TIRS_STORAGE_BACKEND", "local").strip().lower()
    if provider != "local":
        raise RuntimeError(
            f"Storage provider '{provider}' is not configured in this deployment"
        )
    root = os.environ.get("TIRS_STORAGE_ROOT", "/var/lib/tirs/objects")
    return LocalFilesystemStorage(root)
