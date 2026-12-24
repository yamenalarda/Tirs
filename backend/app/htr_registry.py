"""HTR model provenance registry and held-out evaluation workflow.

Model files are not uploaded or served by this API. This module records their
integrity, licensing, dataset provenance, and independently reviewed evaluation.
"""
from __future__ import annotations

import hashlib
import json
import os
from typing import Any, Literal
from uuid import uuid4

from fastapi import APIRouter, Depends, File, HTTPException, UploadFile
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field

from app.auth import _audit, _connect, require_roles
from app.htr_storage import resolve_evaluation_key, resolve_model_key

router = APIRouter(prefix="/api/v1", tags=["HTR model registry"])
EXPERT_ROLES = ("expert", "admin")


class ModelRegistrationInput(BaseModel):
    model_name: str = Field(min_length=3, max_length=120)
    model_version: str = Field(min_length=1, max_length=40)
    engine_name: str = Field(default="kraken", min_length=1, max_length=80)
    engine_version: str = Field(min_length=1, max_length=40)
    artifact_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    artifact_license: str = Field(min_length=3, max_length=2000)
    training_export_id: int = Field(gt=0)


class ModelEvaluationInput(BaseModel):
    evaluation_export_id: int = Field(gt=0)
    cer: float = Field(ge=0, allow_inf_nan=False)
    wer: float = Field(ge=0, allow_inf_nan=False)
    line_count: int = Field(gt=0)
    character_count: int = Field(gt=0)
    word_count: int = Field(gt=0)
    report_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    unicode_normalization: str = Field(pattern=r"^(none|NFC|NFD)$")
    whitespace_policy: str = Field(min_length=3, max_length=500)
    evaluation_method: str = Field(min_length=3, max_length=500)


class ProcessingPermissionInput(BaseModel):
    allows_processing: bool
    review_note: str = Field(min_length=20, max_length=4000)


class EvaluationJobInput(BaseModel):
    evaluation_export_id: int = Field(gt=0)


class ModelValidationInput(BaseModel):
    validation_note: str = Field(min_length=20, max_length=4000)


@router.post("/expert/htr/models", status_code=201)
def register_htr_model(
    payload: ModelRegistrationInput,
    user: dict[str, Any] = Depends(require_roles(*EXPERT_ROLES)),
):
    with _connect() as connection:
        with connection.cursor() as cursor:
            dataset = cursor.execute(
                "SELECT id, status FROM htr_dataset_exports WHERE id = %s FOR UPDATE",
                (payload.training_export_id,),
            ).fetchone()
            if dataset is None:
                raise HTTPException(status_code=404, detail="Training dataset snapshot not found")
            if dataset["status"] != "exported":
                raise HTTPException(status_code=409, detail="Model provenance requires an exported dataset snapshot")
            split_counts = cursor.execute(
                """SELECT split, COUNT(*) AS item_count
                   FROM htr_dataset_export_items WHERE export_id = %s
                   GROUP BY split""",
                (payload.training_export_id,),
            ).fetchall()
            counts = {row["split"]: row["item_count"] for row in split_counts}
            if counts.get("train", 0) < 1 or counts.get("validation", 0) < 1:
                raise HTTPException(status_code=409, detail="Training and validation splits must both contain reviewed lines")
            try:
                model = cursor.execute(
                    """INSERT INTO htr_models
                       (model_name, model_version, engine_name, engine_version,
                        artifact_sha256, artifact_license, training_export_id, created_by)
                       VALUES (%s, %s, %s, %s, %s, %s, %s, %s)
                       RETURNING id, model_name, model_version, engine_name,
                                 engine_version, artifact_sha256, artifact_license,
                                 training_export_id, status, created_by, created_at""",
                    (payload.model_name, payload.model_version, payload.engine_name,
                     payload.engine_version, payload.artifact_sha256,
                     payload.artifact_license, payload.training_export_id, user["id"]),
                ).fetchone()
            except Exception as exc:
                if getattr(exc, "sqlstate", None) == "23505":
                    raise HTTPException(status_code=409, detail="Model name and version already exist") from exc
                raise
            _audit(cursor, user["id"], "htr.model_registered", None,
                   {"model_id": model["id"], "training_export_id": payload.training_export_id,
                    "artifact_sha256": payload.artifact_sha256})
    return dict(model)


@router.get("/expert/htr/models")
def list_htr_models(
    user: dict[str, Any] = Depends(require_roles(*EXPERT_ROLES)),
):
    with _connect() as connection:
        rows = connection.execute(
            """SELECT m.id, m.model_name, m.model_version, m.engine_name,
                      m.engine_version, m.artifact_sha256, m.artifact_license,
                      m.training_export_id, m.status, m.created_at,
                      m.validated_by, m.validated_at,
                      (m.artifact_object_key IS NOT NULL) AS artifact_uploaded,
                      COUNT(ev.id) FILTER (WHERE ev.metrics->>'source' = 'tirs_kraken_worker') AS evaluation_count
               FROM htr_models m
               LEFT JOIN htr_model_evaluations ev ON ev.model_id = m.id
               GROUP BY m.id
               ORDER BY m.created_at DESC, m.id DESC"""
        ).fetchall()
    return [dict(row) for row in rows]


@router.get("/expert/htr/models/{model_id}")
def get_htr_model(
    model_id: int,
    user: dict[str, Any] = Depends(require_roles(*EXPERT_ROLES)),
):
    with _connect() as connection:
        model = connection.execute(
            """SELECT id, model_name, model_version, engine_name, engine_version,
                      artifact_sha256, artifact_license, training_export_id,
                      status, created_by, created_at, validated_by, validated_at,
                      validation_note, (artifact_object_key IS NOT NULL) AS artifact_uploaded
               FROM htr_models WHERE id = %s""",
            (model_id,),
        ).fetchone()
        if model is None:
            raise HTTPException(status_code=404, detail="HTR model not found")
        evaluations = connection.execute(
            """SELECT id, evaluation_export_id, cer, wer, character_count,
                      word_count, metrics, evaluated_by, evaluated_at
               FROM htr_model_evaluations
               WHERE model_id = %s ORDER BY evaluated_at DESC, id DESC""",
            (model_id,),
        ).fetchall()
    return {**dict(model), "evaluations": [dict(row) for row in evaluations]}


@router.post("/expert/htr/models/{model_id}/evaluations", status_code=201)
def record_htr_model_evaluation(
    model_id: int,
    payload: ModelEvaluationInput,
    user: dict[str, Any] = Depends(require_roles(*EXPERT_ROLES)),
):
    raise HTTPException(status_code=410, detail="Manual CER/WER submission is disabled. Queue a server-executed held-out evaluation job.")
    with _connect() as connection:
        with connection.cursor() as cursor:
            model = cursor.execute(
                """SELECT id, status, training_export_id
                   FROM htr_models WHERE id = %s FOR UPDATE""",
                (model_id,),
            ).fetchone()
            if model is None:
                raise HTTPException(status_code=404, detail="HTR model not found")
            if model["status"] in ("revoked", "retired"):
                raise HTTPException(status_code=409, detail="Revoked or retired models cannot be evaluated")
            exports = cursor.execute(
                """SELECT id, status FROM htr_dataset_exports
                   WHERE id IN (%s, %s) ORDER BY id FOR UPDATE""",
                (model["training_export_id"], payload.evaluation_export_id),
            ).fetchall()
            by_id = {row["id"]: row for row in exports}
            evaluation_export = by_id.get(payload.evaluation_export_id)
            if evaluation_export is None:
                raise HTTPException(status_code=404, detail="Evaluation dataset snapshot not found")
            if evaluation_export["status"] != "exported":
                raise HTTPException(status_code=409, detail="Evaluation requires an exported dataset snapshot")
            test_rows = cursor.execute(
                """SELECT m.id AS manuscript_id
                   FROM htr_dataset_export_items i
                   JOIN manuscript_pages p ON p.id = i.page_id
                   JOIN manuscripts m ON m.id = p.manuscript_id
                   WHERE i.export_id = %s AND i.split = 'test'
                   ORDER BY m.id""",
                (payload.evaluation_export_id,),
            ).fetchall()
            if len(test_rows) != payload.line_count:
                raise HTTPException(status_code=422, detail="Reported line count must match the held-out test split")
            if not test_rows:
                raise HTTPException(status_code=409, detail="The held-out test split is empty")
            overlap = cursor.execute(
                """SELECT DISTINCT train_manuscript.id
                   FROM htr_dataset_export_items train_item
                   JOIN manuscript_pages train_page ON train_page.id = train_item.page_id
                   JOIN manuscripts train_manuscript ON train_manuscript.id = train_page.manuscript_id
                   JOIN htr_dataset_export_items test_item
                     ON test_item.export_id = %s AND test_item.split = 'test'
                   JOIN manuscript_pages test_page ON test_page.id = test_item.page_id
                   WHERE train_item.export_id = %s
                     AND train_item.split IN ('train', 'validation')
                     AND train_manuscript.id = test_page.manuscript_id
                   LIMIT 1""",
                (payload.evaluation_export_id, model["training_export_id"]),
            ).fetchone()
            if overlap:
                raise HTTPException(status_code=409, detail="Test manuscripts overlap with the model's training or validation manuscripts")
            metrics = {
                "report_sha256": payload.report_sha256,
                "unicode_normalization": payload.unicode_normalization,
                "whitespace_policy": payload.whitespace_policy,
                "evaluation_method": payload.evaluation_method,
                "test_line_count": payload.line_count,
                "held_out_split": "test",
                "test_manuscript_count": len({row["manuscript_id"] for row in test_rows}),
            }
            try:
                evaluation = cursor.execute(
                    """INSERT INTO htr_model_evaluations
                       (model_id, evaluation_export_id, cer, wer, character_count,
                        word_count, metrics, evaluated_by)
                       VALUES (%s, %s, %s, %s, %s, %s, %s::jsonb, %s)
                       RETURNING id, model_id, evaluation_export_id, cer, wer,
                                 character_count, word_count, metrics,
                                 evaluated_by, evaluated_at""",
                    (model_id, payload.evaluation_export_id, payload.cer, payload.wer,
                     payload.character_count, payload.word_count,
                     json.dumps(metrics), user["id"]),
                ).fetchone()
            except Exception as exc:
                if getattr(exc, "sqlstate", None) == "23505":
                    raise HTTPException(status_code=409, detail="This model already has an evaluation for that dataset snapshot") from exc
                raise
            _audit(cursor, user["id"], "htr.model_evaluated", None,
                   {"model_id": model_id, "evaluation_id": evaluation["id"],
                    "evaluation_export_id": payload.evaluation_export_id,
                    "cer": payload.cer, "wer": payload.wer,
                    "report_sha256": payload.report_sha256})
    return dict(evaluation)


@router.post("/admin/htr/models/{model_id}/validate")
def validate_htr_model(
    model_id: int,
    payload: ModelValidationInput,
    user: dict[str, Any] = Depends(require_roles("admin")),
):
    with _connect() as connection:
        with connection.cursor() as cursor:
            model = cursor.execute(
                """SELECT id, status, created_by, training_export_id
                   FROM htr_models WHERE id = %s FOR UPDATE""",
                (model_id,),
            ).fetchone()
            if model is None:
                raise HTTPException(status_code=404, detail="HTR model not found")
            if model["status"] != "candidate":
                raise HTTPException(status_code=409, detail="Only candidate models can be validated")
            if model["created_by"] == user["id"]:
                raise HTTPException(status_code=403, detail="Model validation must be independent of its registrant")
            artifact = cursor.execute(
                "SELECT artifact_object_key FROM htr_models WHERE id = %s",
                (model_id,),
            ).fetchone()
            if artifact is None or not artifact["artifact_object_key"]:
                raise HTTPException(status_code=409, detail="A privately stored, checksum-verified model artifact is required before validation")
            evaluation = cursor.execute(
                """SELECT ev.id, ev.evaluation_export_id, ev.metrics,
                          e.status AS export_status
                   FROM htr_model_evaluations ev
                   JOIN htr_dataset_exports e ON e.id = ev.evaluation_export_id
                   WHERE ev.model_id = %s AND ev.metrics->>'source' = 'tirs_kraken_worker'
                   ORDER BY ev.evaluated_at DESC, ev.id DESC LIMIT 1""",
                (model_id,),
            ).fetchone()
            if evaluation is None or evaluation["export_status"] != "exported":
                raise HTTPException(status_code=409, detail="A current held-out test evaluation is required before validation")
            if evaluation["metrics"].get("source") != "tirs_kraken_worker":
                raise HTTPException(status_code=409, detail="Only a server-executed, checksum-verified Kraken evaluation can support model validation")
            if not evaluation["metrics"].get("test_line_count"):
                raise HTTPException(status_code=409, detail="Evaluation report does not contain a non-empty held-out test set")
            updated = cursor.execute(
                """UPDATE htr_models
                   SET status = 'validated', validated_by = %s,
                       validated_at = NOW(), validation_note = %s
                   WHERE id = %s
                   RETURNING id, model_name, model_version, status,
                             validated_by, validated_at, validation_note""",
                (user["id"], payload.validation_note, model_id),
            ).fetchone()
            _audit(cursor, user["id"], "htr.model_validated", None,
                   {"model_id": model_id, "evaluation_id": evaluation["id"],
                    "evaluation_export_id": evaluation["evaluation_export_id"]})
    return dict(updated)


@router.get("/admin/htr/processing-licenses")
def list_htr_processing_licenses(
    user: dict[str, Any] = Depends(require_roles("admin")),
):
    with _connect() as connection:
        rows = connection.execute(
            """SELECT id, license_code, name, rights_holder, review_status,
                      allows_processing, license_uri
               FROM licenses ORDER BY name, id"""
        ).fetchall()
    return [dict(row) for row in rows]


@router.put("/admin/htr/licenses/{license_id}/processing-permission")
def update_htr_processing_permission(
    license_id: int,
    payload: ProcessingPermissionInput,
    user: dict[str, Any] = Depends(require_roles("admin")),
):
    with _connect() as connection:
        with connection.cursor() as cursor:
            license_row = cursor.execute(
                """SELECT id, name, review_status, allows_processing
                   FROM licenses WHERE id = %s FOR UPDATE""",
                (license_id,),
            ).fetchone()
            if license_row is None:
                raise HTTPException(status_code=404, detail="License not found")
            if payload.allows_processing and license_row["review_status"] != "verified":
                raise HTTPException(status_code=409, detail="Processing permission can only be enabled for a verified license")
            updated = cursor.execute(
                """UPDATE licenses SET allows_processing = %s
                   WHERE id = %s
                   RETURNING id, name, review_status, allows_processing""",
                (payload.allows_processing, license_id),
            ).fetchone()
            _audit(cursor, user["id"], "htr.processing_permission_changed", None,
                   {"license_id": license_id, "allows_processing": payload.allows_processing,
                    "review_note": payload.review_note})
    return dict(updated)


@router.post("/admin/htr/models/{model_id}/revoke")
def revoke_htr_model(
    model_id: int,
    user: dict[str, Any] = Depends(require_roles("admin")),
):
    with _connect() as connection:
        with connection.cursor() as cursor:
            model = cursor.execute(
                """UPDATE htr_models
                   SET status = 'revoked'
                   WHERE id = %s AND status IN ('candidate', 'validated', 'retired')
                   RETURNING id, model_name, model_version, status, artifact_object_key""",
                (model_id,),
            ).fetchone()
            if model is None:
                exists = cursor.execute("SELECT id FROM htr_models WHERE id = %s", (model_id,)).fetchone()
                if exists is None:
                    raise HTTPException(status_code=404, detail="HTR model not found")
                raise HTTPException(status_code=409, detail="Model is already revoked or cannot be revoked")
            _audit(cursor, user["id"], "htr.model_revoked", None,
                   {"model_id": model_id, "artifact_purge_required": bool(model["artifact_object_key"])})
    return dict(model)


@router.post("/expert/htr/models/{model_id}/evaluation-jobs", status_code=202)
def queue_htr_model_evaluation(
    model_id: int,
    payload: EvaluationJobInput,
    user: dict[str, Any] = Depends(require_roles(*EXPERT_ROLES)),
):
    with _connect() as connection:
        with connection.cursor() as cursor:
            model = cursor.execute(
                """SELECT id, status, training_export_id, artifact_sha256, artifact_object_key
                   FROM htr_models WHERE id = %s FOR UPDATE""",
                (model_id,),
            ).fetchone()
            if model is None:
                raise HTTPException(status_code=404, detail="HTR model not found")
            if model["status"] != "candidate" or not model["artifact_object_key"]:
                raise HTTPException(status_code=409, detail="Evaluation requires a candidate model with a privately stored artifact")
            evaluation_export = cursor.execute(
                """SELECT id, status, item_count, manifest_sha256, export_key
                   FROM htr_dataset_exports WHERE id = %s FOR UPDATE""",
                (payload.evaluation_export_id,),
            ).fetchone()
            if evaluation_export is None:
                raise HTTPException(status_code=404, detail="Evaluation dataset snapshot not found")
            if evaluation_export["status"] != "exported" or not evaluation_export["manifest_sha256"] or not evaluation_export["export_key"]:
                raise HTTPException(status_code=409, detail="Evaluation requires a complete exported snapshot")
            eligible = cursor.execute(
                """SELECT COUNT(*) AS count FROM htr_dataset_export_items i
                   JOIN training_eligible_revisions v
                     ON v.revision_id = i.revision_id
                    AND v.approval_id = i.training_approval_id
                    AND v.transcription_license_id = i.transcription_license_id
                   WHERE i.export_id = %s""",
                (payload.evaluation_export_id,),
            ).fetchone()["count"]
            if eligible != evaluation_export["item_count"]:
                raise HTTPException(status_code=403, detail="Evaluation dataset contains lines whose rights are no longer valid")
            test_rows = cursor.execute(
                """SELECT COUNT(*) AS line_count, COUNT(DISTINCT m.id) AS manuscript_count
                   FROM htr_dataset_export_items i
                   JOIN manuscript_pages p ON p.id = i.page_id
                   JOIN manuscripts m ON m.id = p.manuscript_id
                   WHERE i.export_id = %s AND i.split = 'test'""",
                (payload.evaluation_export_id,),
            ).fetchone()
            if not test_rows["line_count"] or not test_rows["manuscript_count"]:
                raise HTTPException(status_code=409, detail="Evaluation snapshot has no held-out test manuscripts")
            overlap = cursor.execute(
                """SELECT 1
                   FROM htr_dataset_export_items train_item
                   JOIN manuscript_pages train_page ON train_page.id = train_item.page_id
                   JOIN htr_dataset_export_items test_item
                     ON test_item.export_id = %s AND test_item.split = 'test'
                   JOIN manuscript_pages test_page ON test_page.id = test_item.page_id
                   WHERE train_item.export_id = %s
                     AND train_item.split IN ('train', 'validation')
                     AND train_page.manuscript_id = test_page.manuscript_id
                   LIMIT 1""",
                (payload.evaluation_export_id, model["training_export_id"]),
            ).fetchone()
            if overlap:
                raise HTTPException(status_code=409, detail="Evaluation test manuscripts overlap with this model's training or validation manuscripts")
            existing_job = cursor.execute(
                """SELECT id, status FROM htr_model_evaluation_jobs
                   WHERE model_id = %s AND evaluation_export_id = %s FOR UPDATE""",
                (model_id, payload.evaluation_export_id),
            ).fetchone()
            if existing_job:
                if existing_job["status"] != "failed":
                    raise HTTPException(status_code=409, detail="An evaluation job already exists for this model and dataset")
                job = cursor.execute(
                    """UPDATE htr_model_evaluation_jobs
                       SET status = 'queued', error_code = NULL, evaluation_id = NULL,
                           report_object_key = NULL, report_sha256 = NULL,
                           started_at = NULL, completed_at = NULL, updated_at = NOW(),
                           requested_by = %s
                       WHERE id = %s
                       RETURNING id, model_id, evaluation_export_id, status, created_at""",
                    (user["id"], existing_job["id"]),
                ).fetchone()
            else:
                job = cursor.execute(
                    """INSERT INTO htr_model_evaluation_jobs
                       (model_id, evaluation_export_id, requested_by)
                       VALUES (%s, %s, %s)
                       RETURNING id, model_id, evaluation_export_id, status, created_at""",
                    (model_id, payload.evaluation_export_id, user["id"]),
                ).fetchone()
            _audit(cursor, user["id"], "htr.model_evaluation_queued", None,
                   {"evaluation_job_id": job["id"], "model_id": model_id,
                    "evaluation_export_id": payload.evaluation_export_id})
    return dict(job)


@router.get("/expert/htr/evaluation-jobs")
def list_htr_evaluation_jobs(
    user: dict[str, Any] = Depends(require_roles(*EXPERT_ROLES)),
):
    with _connect() as connection:
        rows = connection.execute(
            """SELECT j.id, j.model_id, m.model_name, m.model_version,
                      j.evaluation_export_id, j.status, j.evaluation_id,
                      j.report_sha256, j.error_code, j.created_at,
                      j.started_at, j.completed_at,
                      ev.cer, ev.wer, ev.metrics
               FROM htr_model_evaluation_jobs j
               JOIN htr_models m ON m.id = j.model_id
               LEFT JOIN htr_model_evaluations ev ON ev.id = j.evaluation_id
               ORDER BY j.created_at DESC, j.id DESC LIMIT 100"""
        ).fetchall()
    return [dict(row) for row in rows]


@router.get("/expert/htr/evaluation-jobs/{job_id}")
def get_htr_evaluation_job(
    job_id: int,
    user: dict[str, Any] = Depends(require_roles(*EXPERT_ROLES)),
):
    with _connect() as connection:
        row = connection.execute(
            """SELECT id, model_id, evaluation_export_id, requested_by,
                      status, evaluation_id, report_sha256, error_code,
                      created_at, started_at, completed_at
               FROM htr_model_evaluation_jobs WHERE id = %s""",
            (job_id,),
        ).fetchone()
    if row is None:
        raise HTTPException(status_code=404, detail="HTR evaluation job not found")
    return dict(row)


@router.get("/expert/htr/evaluation-jobs/{job_id}/report")
def download_htr_evaluation_report(
    job_id: int,
    user: dict[str, Any] = Depends(require_roles(*EXPERT_ROLES)),
):
    with _connect() as connection:
        row = connection.execute(
            """SELECT status, report_object_key, report_sha256
               FROM htr_model_evaluation_jobs WHERE id = %s""",
            (job_id,),
        ).fetchone()
    if row is None:
        raise HTTPException(status_code=404, detail="HTR evaluation job not found")
    if row["status"] != "completed" or not row["report_object_key"] or not row["report_sha256"]:
        raise HTTPException(status_code=409, detail="A completed evaluation report is not available")
    path = resolve_evaluation_key(row["report_object_key"])
    if not path.is_file() or hashlib.sha256(path.read_bytes()).hexdigest() != row["report_sha256"]:
        raise HTTPException(status_code=409, detail="Private evaluation report integrity check failed")
    return FileResponse(path, media_type="application/json",
                        filename=f"tirs-htr-evaluation-{job_id}.json")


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

    final_key = f"{uuid4().hex}.safetensors"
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
            try:
                import json
                json.loads(header)
            except (UnicodeDecodeError, ValueError):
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


class TrainingJobInput(BaseModel):
    dataset_export_id: int = Field(gt=0)
    model_name: str = Field(min_length=3, max_length=120, pattern=r"^[A-Za-z0-9][A-Za-z0-9._ -]*$")
    model_version: str = Field(min_length=1, max_length=40, pattern=r"^[A-Za-z0-9][A-Za-z0-9._-]*$")
    artifact_license: str = Field(min_length=3, max_length=2000)
    architecture: Literal["vgsl", "ppocrv6"] = "vgsl"
    epochs: int = Field(default=24, ge=1, le=200)
    batch_size: int = Field(default=8, ge=1, le=64)
    seed: int = Field(default=42, ge=0, le=2147483647)


@router.post("/expert/htr/training-jobs", status_code=202)
def create_htr_training_job(
    payload: TrainingJobInput,
    user: dict[str, Any] = Depends(require_roles(*EXPERT_ROLES)),
):
    with _connect() as connection:
        with connection.cursor() as cursor:
            dataset = cursor.execute(
                """SELECT id, status, item_count, export_key, manifest_sha256
                   FROM htr_dataset_exports WHERE id = %s FOR UPDATE""",
                (payload.dataset_export_id,),
            ).fetchone()
            if dataset is None:
                raise HTTPException(status_code=404, detail="HTR dataset snapshot not found")
            if dataset["status"] != "exported" or not dataset["export_key"] or not dataset["manifest_sha256"]:
                raise HTTPException(status_code=409, detail="Training requires a fully exported dataset snapshot")
            counts = cursor.execute(
                """SELECT i.split, COUNT(*) AS item_count,
                          COUNT(DISTINCT m.id) AS manuscript_count
                   FROM htr_dataset_export_items i
                   JOIN manuscript_pages p ON p.id = i.page_id
                   JOIN manuscripts m ON m.id = p.manuscript_id
                   WHERE i.export_id = %s
                   GROUP BY i.split""",
                (payload.dataset_export_id,),
            ).fetchall()
            split_counts = {row["split"]: row for row in counts}
            if any(split not in split_counts or split_counts[split]["item_count"] < 1
                   or split_counts[split]["manuscript_count"] < 1
                   for split in ("train", "validation", "test")):
                raise HTTPException(status_code=409, detail="Training requires non-empty train, validation, and held-out test manuscript splits")
            overlap = cursor.execute(
                """SELECT COUNT(*) AS overlap_count FROM (
                     SELECT m.id
                     FROM htr_dataset_export_items i
                     JOIN manuscript_pages p ON p.id = i.page_id
                     JOIN manuscripts m ON m.id = p.manuscript_id
                     WHERE i.export_id = %s
                     GROUP BY m.id HAVING COUNT(DISTINCT i.split) > 1
                   ) overlaps""",
                (payload.dataset_export_id,),
            ).fetchone()["overlap_count"]
            if overlap:
                raise HTTPException(status_code=409, detail="A manuscript appears in more than one dataset split")
            eligible = cursor.execute(
                """SELECT COUNT(*) AS item_count
                   FROM htr_dataset_export_items i
                   JOIN training_eligible_revisions v
                     ON v.revision_id = i.revision_id
                    AND v.approval_id = i.training_approval_id
                    AND v.transcription_license_id = i.transcription_license_id
                   WHERE i.export_id = %s""",
                (payload.dataset_export_id,),
            ).fetchone()["item_count"]
            if eligible != dataset["item_count"]:
                raise HTTPException(status_code=403, detail="Dataset contains lines whose training rights are no longer valid")
            existing_model = cursor.execute(
                "SELECT id FROM htr_models WHERE model_name = %s AND model_version = %s",
                (payload.model_name, payload.model_version),
            ).fetchone()
            if existing_model:
                raise HTTPException(status_code=409, detail="A model with this name and version is already registered")
            try:
                job = cursor.execute(
                    """INSERT INTO htr_training_jobs
                       (dataset_export_id, requested_by, model_name, model_version,
                        artifact_license, architecture, epochs, batch_size, seed)
                       VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s)
                       RETURNING id, dataset_export_id, model_name, model_version,
                                 architecture, epochs, batch_size, seed, status, created_at""",
                    (payload.dataset_export_id, user["id"], payload.model_name,
                     payload.model_version, payload.artifact_license, payload.architecture,
                     payload.epochs, payload.batch_size, payload.seed),
                ).fetchone()
            except Exception as exc:
                if getattr(exc, "sqlstate", None) == "23505":
                    raise HTTPException(status_code=409, detail="A training job or model with this name and version already exists") from exc
                raise
            _audit(cursor, user["id"], "htr.training_queued", None,
                   {"training_job_id": job["id"], "dataset_export_id": payload.dataset_export_id,
                    "architecture": payload.architecture, "epochs": payload.epochs,
                    "batch_size": payload.batch_size})
    return dict(job)


@router.get("/expert/htr/training-jobs")
def list_htr_training_jobs(
    user: dict[str, Any] = Depends(require_roles(*EXPERT_ROLES)),
):
    with _connect() as connection:
        rows = connection.execute(
            """SELECT id, dataset_export_id, requested_by, model_name, model_version,
                      architecture, epochs, batch_size, seed, status, model_id,
                      error_code, created_at, started_at, completed_at, updated_at
               FROM htr_training_jobs ORDER BY created_at DESC, id DESC LIMIT 100"""
        ).fetchall()
    return [dict(row) for row in rows]


@router.get("/expert/htr/training-jobs/{job_id}")
def get_htr_training_job(
    job_id: int,
    user: dict[str, Any] = Depends(require_roles(*EXPERT_ROLES)),
):
    with _connect() as connection:
        row = connection.execute(
            """SELECT id, dataset_export_id, requested_by, model_name, model_version,
                      artifact_license, architecture, epochs, batch_size, seed, status,
                      model_id, output_metadata, error_code, created_at, started_at,
                      completed_at, updated_at
               FROM htr_training_jobs WHERE id = %s""",
            (job_id,),
        ).fetchone()
    if row is None:
        raise HTTPException(status_code=404, detail="HTR training job not found")
    return dict(row)


@router.get("/expert/htr/processable-pages")
def list_htr_processable_pages(
    user: dict[str, Any] = Depends(require_roles(*EXPERT_ROLES)),
):
    with _connect() as connection:
        rows = connection.execute(
            """SELECT p.id, p.page_label, p.folio_label, p.media_type,
                      p.width_px, p.height_px, p.license_id,
                      m.id AS manuscript_id, m.shelfmark, m.title
               FROM manuscript_pages p
               JOIN manuscripts m ON m.id = p.manuscript_id
               JOIN licenses l ON l.id = p.license_id
               WHERE p.record_status = 'published'
                 AND l.review_status = 'verified'
                 AND l.allows_processing = TRUE
               ORDER BY m.shelfmark, p.sequence_number NULLS LAST, p.id"""
        ).fetchall()
    return [dict(row) for row in rows]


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
            """SELECT j.id, j.page_id, j.model_id, j.requested_by, j.status,
                      j.result_revision_ids, j.error_code, j.created_at, j.started_at,
                      j.completed_at, j.updated_at,
                      COALESCE((
                        SELECT jsonb_agg(jsonb_build_object(
                          'id', tr.id, 'page_line_id', tr.page_line_id,
                          'text_syriac', tr.text_syriac, 'review_status', tr.review_status,
                          'htr_confidence', tr.htr_confidence,
                          'htr_raw_confidences', tr.htr_raw_confidences,
                          'htr_cuts', tr.htr_cuts,
                          'htr_confidence_method', tr.htr_confidence_method
                        ) ORDER BY tr.page_line_id)
                        FROM transcription_revisions tr
                        WHERE tr.id IN (
                          SELECT value::bigint
                          FROM jsonb_array_elements_text(j.result_revision_ids)
                        )
                      ), '[]'::jsonb) AS result_revisions
               FROM htr_inference_jobs j WHERE j.id = %s""",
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
            """SELECT j.id, j.page_id, j.model_id, j.requested_by, j.status,
                      j.result_revision_ids, j.error_code, j.created_at, j.started_at,
                      j.completed_at, j.updated_at,
                      COALESCE((
                        SELECT jsonb_agg(jsonb_build_object(
                          'id', tr.id, 'page_line_id', tr.page_line_id,
                          'text_syriac', tr.text_syriac, 'review_status', tr.review_status,
                          'htr_confidence', tr.htr_confidence,
                          'htr_raw_confidences', tr.htr_raw_confidences,
                          'htr_cuts', tr.htr_cuts,
                          'htr_confidence_method', tr.htr_confidence_method
                        ) ORDER BY tr.page_line_id)
                        FROM transcription_revisions tr
                        WHERE tr.id IN (
                          SELECT value::bigint
                          FROM jsonb_array_elements_text(j.result_revision_ids)
                        )
                      ), '[]'::jsonb) AS result_revisions
               FROM htr_inference_jobs j
               ORDER BY j.created_at DESC, j.id DESC LIMIT %s""",
            (limit,),
        ).fetchall()
    return [dict(row) for row in rows]
