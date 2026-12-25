"""One-shot, admin-only Backblaze B2 connectivity diagnostic."""
from __future__ import annotations

import logging
from http.client import BadStatusLine
import os
from urllib.error import HTTPError, URLError
from urllib.parse import quote
from urllib.request import Request, urlopen

from fastapi import APIRouter, Depends, HTTPException

from app.auth import require_roles
from app.storage import get_storage_backend

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/api/v1/admin/storage", tags=["storage diagnostics"])

# A deterministic 1x1 PNG; synthetic test content only, never a manuscript image.
_SYNTHETIC_PNG = bytes.fromhex(
    "89504e470d0a1a0a0000000d49484452000000010000000108060000001f15c489"
    "0000000b49444154789c6360000200000500017a5eab3f0000000049454e44ae426082"
)


def _protocol_hint(exc: BaseException) -> str:
    """Classify malformed HTTP status-line bytes without exposing response content."""
    current: BaseException | None = exc
    while current is not None:
        if isinstance(current, BadStatusLine):
            line = getattr(current, "line", "")
            raw = line if isinstance(line, bytes) else str(line).encode("latin-1", "replace")
            if not raw:
                return "empty_response"
            if raw.startswith(b"HTTP/"):
                return "malformed_http_status_line"
            if len(raw) >= 2 and raw[0] in {0x14, 0x15, 0x16, 0x17} and raw[1] == 0x03:
                return "tls_record_received_as_http"
            if raw.startswith(b"<"):
                return "html_response_received_as_http"
            if raw.startswith((b"{", b"[")):
                return "json_response_received_as_http"
            if all(32 <= byte < 127 for byte in raw[:32]):
                return "unexpected_plain_text"
            return "non_http_bytes"
        current = current.__cause__ or current.__context__
    return ""


def _safe_failure(stage: str, exc: Exception) -> tuple[str, str, int | None]:
    """Extract only non-secret diagnostic metadata; never log exception text."""
    current: BaseException | None = exc
    error_code = ""
    http_status: int | None = None
    error_type = type(exc).__name__
    cause_type = error_type
    while current is not None:
        cause_type = type(current).__name__
        response = getattr(current, "response", None)
        if isinstance(response, dict):
            error = response.get("Error")
            if isinstance(error, dict):
                candidate = error.get("Code")
                if isinstance(candidate, (str, int)):
                    error_code = str(candidate)[:80]
            metadata = response.get("ResponseMetadata")
            if isinstance(metadata, dict) and isinstance(metadata.get("HTTPStatusCode"), int):
                http_status = metadata["HTTPStatusCode"]
        code = getattr(current, "code", None)
        if http_status is None and isinstance(code, int):
            http_status = code
        if isinstance(current, HTTPError) and http_status is None:
            http_status = current.code
        current = current.__cause__ or current.__context__
    protocol_hint = _protocol_hint(exc)
    logger.error(
        "B2 diagnostic failed: stage=%s error_type=%s cause_type=%s error_code=%s http_status=%s protocol_hint=%s",
        stage, error_type, cause_type, error_code or "unavailable",
        http_status or "unavailable", protocol_hint or "unavailable",
    )
    safe_detail = f"B2 diagnostic failed at stage '{stage}' ({error_type}; cause={cause_type}"
    if error_code:
        safe_detail += f", code={error_code}"
    if http_status:
        safe_detail += f", HTTP {http_status}"
    if protocol_hint:
        safe_detail += f", protocol_hint={protocol_hint}"
    return safe_detail + ").", error_type, http_status


@router.post("/diagnostics")
def run_storage_diagnostic(
    _admin: dict = Depends(require_roles("admin")),
) -> dict[str, object]:
    """Exercise B2 write/read/delete and verify anonymous reads are denied.

    Enable temporarily with TIRS_ENABLE_STORAGE_DIAGNOSTICS=true. The route
    remains admin-authenticated and is disabled by default.
    """
    if os.environ.get("TIRS_ENABLE_STORAGE_DIAGNOSTICS", "").strip().lower() != "true":
        raise HTTPException(status_code=404, detail="Storage diagnostics are disabled")

    try:
        storage = get_storage_backend("b2")
    except RuntimeError as exc:
        detail, _, _ = _safe_failure("configuration", exc)
        raise HTTPException(status_code=503, detail=detail) from exc

    object_key: str | None = None
    checks = {
        "upload": False,
        "read_back_match": False,
        "anonymous_access_denied": False,
        "delete": False,
    }
    failure: tuple[str, Exception] | None = None

    try:
        try:
            object_key = storage.put(_SYNTHETIC_PNG, ".png")
            checks["upload"] = True
        except Exception as exc:
            failure = ("upload", exc)

        if failure is None:
            try:
                if storage.read(object_key) != _SYNTHETIC_PNG:
                    raise RuntimeError("Synthetic object read-back did not match")
                checks["read_back_match"] = True
            except Exception as exc:
                failure = ("read_back", exc)

        if failure is None:
            public_url = (
                f"{storage.endpoint_url.rstrip('/')}/{quote(storage.bucket, safe='')}/"
                f"{quote(object_key, safe='/')}"
            )
            try:
                try:
                    with urlopen(Request(public_url, method="GET"), timeout=10) as response:
                        response.read(1)
                        raise RuntimeError("Anonymous read unexpectedly succeeded")
                except HTTPError as exc:
                    if exc.code not in {401, 403}:
                        raise
                    checks["anonymous_access_denied"] = True
            except Exception as exc:
                failure = ("anonymous_access", exc)
    finally:
        if object_key is not None:
            try:
                storage.delete(object_key)
                checks["delete"] = True
            except Exception as exc:
                if failure is None:
                    failure = ("delete", exc)
                else:
                    logger.error(
                        "B2 diagnostic cleanup also failed: error_type=%s",
                        type(exc).__name__,
                    )

    if failure is not None:
        detail, _, _ = _safe_failure(failure[0], failure[1])
        raise HTTPException(status_code=503, detail=detail) from failure[1]
    if not all(checks.values()):
        raise HTTPException(
            status_code=503,
            detail="B2 diagnostic did not pass every check; inspect stage results.",
        )
    return {"status": "passed", "checks": checks}
