"""Private manuscript image storage with local and Backblaze B2 adapters."""
from __future__ import annotations

import os
import uuid
from abc import ABC, abstractmethod
from pathlib import Path
from typing import Any

from botocore.config import Config


class StorageBackend(ABC):
    backend_name: str

    @abstractmethod
    def put(self, content: bytes, suffix: str) -> str:
        """Persist bytes and return an opaque object key."""

    @abstractmethod
    def read(self, object_key: str) -> bytes:
        """Read an existing object from private storage."""

    @abstractmethod
    def delete(self, object_key: str) -> None:
        """Delete an object after a failed database transaction."""


class LocalStorageBackend(StorageBackend):
    backend_name = "local"

    def __init__(self, root: str | Path | None = None) -> None:
        configured = root or os.environ.get("TIRS_STORAGE_ROOT", "/var/lib/tirs/private")
        self.root = Path(configured).expanduser().resolve()
        self.root.mkdir(parents=True, exist_ok=True)

    def _path(self, object_key: str) -> Path:
        candidate = (self.root / object_key).resolve()
        if not candidate.is_relative_to(self.root) or candidate == self.root:
            raise ValueError("Invalid object key")
        return candidate

    def put(self, content: bytes, suffix: str) -> str:
        safe_suffix = suffix.lower()
        if safe_suffix not in {".jpg", ".jpeg", ".png", ".tif", ".tiff", ".webp"}:
            raise ValueError("Unsupported image suffix")
        object_key = f"manuscripts/{uuid.uuid4().hex}{safe_suffix}"
        target = self._path(object_key)
        target.parent.mkdir(parents=True, exist_ok=True)
        with target.open("xb") as stream:
            stream.write(content)
        return object_key

    def resolve(self, object_key: str) -> Path:
        """Resolve a local object key to its private filesystem path."""
        return self._path(object_key)

    def read(self, object_key: str) -> bytes:
        target = self._path(object_key)
        if not target.is_file():
            raise FileNotFoundError("Stored manuscript image not found")
        return target.read_bytes()

    def delete(self, object_key: str) -> None:
        self._path(object_key).unlink(missing_ok=True)


class UnavailableStorageBackend(StorageBackend):
    """Fail closed until private object storage is provisioned in the storage milestone."""

    backend_name = "disabled"

    @staticmethod
    def _unavailable() -> None:
        raise RuntimeError("Private manuscript storage has not been configured.")

    def put(self, content: bytes, suffix: str) -> str:
        self._unavailable()

    def read(self, object_key: str) -> bytes:
        self._unavailable()

    def delete(self, object_key: str) -> None:
        self._unavailable()


class BackblazeB2StorageBackend(StorageBackend):
    """S3-compatible private object storage backed by Backblaze B2."""

    backend_name = "b2"

    def __init__(self, client: Any | None = None) -> None:
        self.endpoint_url = os.environ.get("TIRS_B2_ENDPOINT_URL", "").strip()
        self.region = os.environ.get("TIRS_B2_REGION", "").strip()
        access_key = os.environ.get("TIRS_B2_ACCESS_KEY_ID", "").strip()
        secret_key = os.environ.get("TIRS_B2_SECRET_ACCESS_KEY", "").strip()
        self.bucket = os.environ.get("TIRS_B2_BUCKET", "").strip()
        configured = {
            "TIRS_B2_ENDPOINT_URL": self.endpoint_url,
            "TIRS_B2_REGION": self.region,
            "TIRS_B2_ACCESS_KEY_ID": access_key,
            "TIRS_B2_SECRET_ACCESS_KEY": secret_key,
            "TIRS_B2_BUCKET": self.bucket,
        }
        missing = [name for name, value in configured.items() if not value]
        if missing:
            # Report names only; never include credential values in errors or logs.
            raise RuntimeError(
                "B2 storage requires complete configuration; missing or empty: " + ", ".join(missing)
            )
        if client is None:
            try:
                import boto3
            except ImportError as exc:
                raise RuntimeError("Install the boto3 dependency to use B2 storage.") from exc
            client = boto3.client(
                "s3",
                endpoint_url=self.endpoint_url,
                aws_access_key_id=access_key,
                aws_secret_access_key=secret_key,
                region_name=self.region,
                config=Config(
                    signature_version="s3v4",
                    s3={"addressing_style": "path"},
                ),
            )
        self.client = client

    @staticmethod
    def _validate_key(object_key: str) -> str:
        if (not object_key or object_key.startswith("/") or
                any(part in {"", ".", ".."} for part in object_key.split("/"))):
            raise ValueError("Invalid object key")
        return object_key

    def put(self, content: bytes, suffix: str) -> str:
        safe_suffix = suffix.lower()
        if safe_suffix not in {".jpg", ".jpeg", ".png", ".tif", ".tiff", ".webp"}:
            raise ValueError("Unsupported image suffix")
        key = self._validate_key(f"manuscripts/{uuid.uuid4().hex}{safe_suffix}")
        try:
            self.client.put_object(Bucket=self.bucket, Key=key, Body=content)
        except Exception as exc:
            raise RuntimeError("Could not write manuscript image to Backblaze B2.") from exc
        return key

    def read(self, object_key: str) -> bytes:
        key = self._validate_key(object_key)
        try:
            response = self.client.get_object(Bucket=self.bucket, Key=key)
            body = response["Body"]
            try:
                return body.read()
            finally:
                close = getattr(body, "close", None)
                if close:
                    close()
        except Exception as exc:
            response = getattr(exc, "response", {})
            code = str(response.get("Error", {}).get("Code", ""))
            if code in {"NoSuchKey", "404", "NotFound"}:
                raise FileNotFoundError("Stored manuscript image not found") from exc
            raise RuntimeError("Could not read manuscript image from Backblaze B2.") from exc

    def delete(self, object_key: str) -> None:
        key = self._validate_key(object_key)
        try:
            self.client.delete_object(Bucket=self.bucket, Key=key)
        except Exception as exc:
            raise RuntimeError("Could not delete manuscript image from Backblaze B2.") from exc


def get_storage_backend(backend_name: str | None = None) -> StorageBackend:
    """Return the configured private storage implementation.

    Passing a persisted backend name allows deployments to read existing objects
    after a controlled storage migration without making the bucket public.
    """
    backend = (backend_name or os.environ.get("TIRS_STORAGE_BACKEND", "local")).strip().lower()
    if backend == "local":
        return LocalStorageBackend()
    if backend == "b2":
        return BackblazeB2StorageBackend()
    if backend == "disabled":
        return UnavailableStorageBackend()
    raise RuntimeError(f"Unsupported TIRS_STORAGE_BACKEND '{backend}'.")
