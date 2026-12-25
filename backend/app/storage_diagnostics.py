""""One-shot, admin-only Backblaze B2 connectivity diagnostic."""
from __future__ import annotations

import os
from urllib.error import HTTPError, URLError
from urllib.parse import quote
from urllib.request import Request, urlopen

from fastapi import APIRouter, Depends, HTTPException

from app.auth import require_roles
from app.storage import get_storage_backend

router = APIRouter(prefix="/api/v1/admin/storage", tags=["storage diagnostics"])

# A deterministic 1x1 PNG; synthetic test content only, never a manuscript image.
_SYNTHETIC_PNG = bytes.fromhex(
    "89504e470d0a1a0a0000000d49484452000000010000000108060000001f15c489"
    "0000000b49444154789c6360000200000500017a5eab3f0000000049454e44ae426082"
)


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
        # Safe to return: configuration errors list variable names, never values.
        raise HTTPException(status_code=503, detail=str(exc)) from exc

    object_key: str | None = None
    checks = {
        "upload": False,
        "read_back_match": False,
        "anonymous_access_denied": False,
        "delete": False,
    }
    try:
        object_key = storage.put(_SYNTHETIC_PNG, ".png")
        checks["upload"] = True

        if storage.read(object_key) != _SYNTHETIC_PNG:
            raise RuntimeError("Synthetic object read-back did not match")
        checks["read_back_match"] = True

        public_url = (
            f"{storage.endpoint_url.rstrip('/')}/{quote(storage.bucket, safe='')}/"
            f"{quote(object_key, safe='/')}"
        )
        try:
            with urlopen(Request(public_url, method="GET"), timeout=10) as response:
                # Any successful anonymous response means the bucket/object is public.
                response.read(1)
                checks["anonymous_access_denied"] = False
        except HTTPError as exc:
            if exc.code not in {401, 403}:
                raise RuntimeError("Anonymous B2 access did not return a deny status") from exc
            checks["anonymous_access_denied"] = True
        except URLError as exc:
            raise RuntimeError("Could not verify anonymous B2 access") from exc
    except Exception as exc:
        raise HTTPException(
            status_code=503,
            detail="Private storage diagnostic failed; inspect backend logs.",
        ) from exc
    finally:
        if object_key is not None:
            try:
                storage.delete(object_key)
                checks["delete"] = True
            except Exception as exc:
                raise HTTPException(
                    status_code=503,
                    detail="Storage diagnostic cleanup failed; inspect backend logs.",
                ) from exc

    if not all(checks.values()):
        raise HTTPException(
            status_code=503,
            detail="Private storage diagnostic did not pass every check.",
        )
    return {"status": "passed", "checks": checks}
