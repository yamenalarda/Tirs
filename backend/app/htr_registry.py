"""HTR model provenance, private artifact upload, and inference job API."""
from __future__ import annotations

import hashlib
import os
import tempfile
from typing import Any
from uuid import uuid4

from fastapi import APIRouter, Depends, File, HTTPException, UploadFile
from pydantic import BaseModel, Field

from app.auth import _audit, _connect, require_roles
from app.htr_storage import model_root, resolve_model_key

router = APIRouter(prefix="/api/v1", tags=["HTR inference"])
EXPERT_ROLES = ("expert", "admin")
MAX_MODEL_BYTES = 512 * 1024 * 1024


class InferenceJobInput(BaseModel):
    page_id: int = Field(gt=0)
    model_id: int = Field(gt=0)


@router.post("/expert/htr/models/{model_id}/artifact", status_code=201)
async def upload_htr_model_artifact(
    model_id: int,
    file: UploadFile = File(...),
    user: dict[str, Any] = Depends(require_roles(*EXPERT_ROLES)),
):
    if not (file.filename or "").lower().endswith(".safetensors"):
        raise HTTPException(status_code=415, detail="Only Kraken safetensors model artifacts are accepted")
    with _connect() as connection:
        model = connection.execute(
            "SELECT id, status, artifact_sha256, artifact_object_key FROM htr_models WHERE id = %s",
            (model_id,),
        ).fetchone()
    if model is None:
        raise HTTPException(status_code=404, detail="HTR model not found")
    if model["status"] != "candidate" or model["artifact_object_key"]:
        raise HTTPException(status_code=409, detail="Only candidate models without an uploaded artifact can receive one")

    root = model_root()
    final_key = f"models/{uuid4().hex}.safetensors"
    final_path = resolve_model_key(final_key)
    final_path.parent.mkdir(parents=True, exist_ok=True)
    temp_path = final_path.with_name(f".{final_path.name}.{uuid4().hex}.upload")
    digest = hashlib.sha256()
    size = 0
    try:
        with temp_path.open("xb") as stream:
            while chunk := await file.read(1024 * 1024):
                size += len(chunk)
                if size > MAX_MODEL_BYTES:
                    raise HTTPException(status_code=413, detail="Model artifact exceeds the 512 MiB limit")
                digest.update(chunk)
                stream.write(chunk)
        if size < 16:
            raise HTTPException(status_code=422, detail="Model artifact is empty or invalid")
        actual_hash = digest.hexdigest()
        if actual_hash != model["artifact_sha256"]:
            raise HTTPException(status_code=422, detail="Uploaded artifact SHA-256 does not match the registered model checksum")
        with temp_path.open("rb") as stream:
            header_length = int.from_bytes(stream.read(8), "little")
            if header_length < 2 or header_length > min(size - 8, 16 * 1024 * 1024):
                raise HTTPException(status_code=415, detail="Invalid safetensors header")
            header = stream.read(header_length)
            if not header.lstrip().startswith(b"{"):
                raise HTTPException(status_code=415, detail="Invalid safetensors metadata")
        os.replace(temp_path, final_path)
        with _connect() as connection:
            with connection.cursor() as cursor:
                updated = cursor.execute(
                    """UPDATE htr_models SET artifact_object_key = %s
                       WHERE id = %s AND status = 'candidate'
                         AND artifact_object_key IS NULL
                       RETURNING id""",
                    (final_key, model_id),
                ).fetchone()
                if updated is None:
                    raise HTTPException(status_code=409, detail="Model changed while the artifact was uploading")
                _audit(cursor, user["id"], "htr.model_artifact_uploaded", None,
                       {"model_id": model_id, "sha256": actual_hash, "bytes": size})
        return {"model_id": model_id, "artifact_sha256": actual_hash, "size_bytes": size, "status": "stored_privately"}
    except Exception:
        temp_path.unlink(missing_ok=True)
        if final_path.exists():
            final_path.unlink(missing_ok=True)
        raise
    finally:
        await file.close()


@router.post("/expert/htr/inference-jobs", status_code=202)
def create_inference_job(
    payload: InferenceJobInput,
    user: dict[str, Any] = Depends(require_roles(*EXPERT_ROLES)),
):
    with _connect() as connection:
        with connection.cursor() as cursor:
            page = cursor.execute(
                """SELECT p.id, p.record_status, p.image_object_key, p.image_sha256,
                          p.license_id, l.review_status AS license_review_status,
                          l.allows_processing
                   FROM manuscript_pages p
                   JOIN licenses l ON l.id = p.license_id
                   WHERE p.id = %s""",
                (payload.page_id,),
            ).fetchone()
            if page is None:
                raise HTTPException(status_code=404, detail="Manuscript page not found")
            if (page["record_status"] != "published"
                    or page["license_review_status"] != "verified"
                    or not page["allows_processing"]):
                raise HTTPException(status_code=403, detail="A published page with separately verified processing permission is required")
            model = cursor.execute(
                """SELECT id, status, artifact_object_key, training_export_id
                   FROM htr_models WHERE id = %s FOR UPDATE""",
                (payload.model_id,),
            ).fetchone()
            if model is None:
                raise HTTPException(status_code=404, detail="HTR model not found")
            if model["status"] != "validated" or not model["artifact_object_key"]:
                raise HTTPException(status_code=409, detail="Inference requires a validated model with a privately stored artifact")
            job = cursor.execute(
                """INSERT INTO htr_inference_jobs (page_id, model_id, requested_by)
                   VALUES (%s, %s, %s)
                   RETURNING id, page_id, model_id, status, created_at""",
                (payload.page_id, payload.model_id, user["id"]),
            ).fetchone()
            _audit(cursor, user["id"], "htr.inference_queued", None,
                   {"job_id": job["id"], "page_id": payload.page_id, "model_id": payload.model_id,
                    "processing_license_id": page["license_id"]})
    return dict(job)


@router.get("/expert/htr/inference-jobs/{job_id}")
def get_inference_job(
    job_id: int,
    user: dict[str, Any] = Depends(require_roles(*EXPERT_ROLES)),
):
    with _connect() as connection:
        row = connection.execute(
            """SELECT id, page_id, model_id, requested_by, status,
                      result_revision_ids, error_code, created_at, started_at,
                      completed_at, updated_at
               FROM htr_inference_jobs WHERE id = %s""",
            (job_id,),
        ).fetchone()
    if row is None:
        raise HTTPException(status_code=404, detail="HTR inference job not found")
    return dict(row)


@router.get("/expert/htr/inference-jobs")
def list_inference_jobs(
    limit: int = 50,
    user: dict[str, Any] = Depends(require_roles(*EXPERT_ROLES)),
):
    if limit < 1 or limit > 100:
        raise HTTPException(status_code=422, detail="Limit must be between 1 and 100")
    with _connect() as connection:
        rows = connection.execute(
            """SELECT id, page_id, model_id, requested_by, status,
                      result_revision_ids, error_code, created_at, started_at,
                      completed_at, updated_at
               FROM htr_inference_jobs ORDER BY created_at DESC, id DESC LIMIT %s""",
            (limit,),
        ).fetchall()
    return [dict(row) for row in rows]
