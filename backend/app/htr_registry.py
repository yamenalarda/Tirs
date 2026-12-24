"""HTR model provenance registry and held-out evaluation workflow.

Model files are not uploaded or served by this API. This module records their
integrity, licensing, dataset provenance, and independently reviewed evaluation.
"""
from __future__ import annotations

import json
from typing import Any

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field

from app.auth import _audit, _connect, require_roles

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
                      m.validated_by, m.validated_at, COUNT(ev.id) AS evaluation_count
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
                      validation_note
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
            evaluation = cursor.execute(
                """SELECT ev.id, ev.evaluation_export_id, ev.metrics,
                          e.status AS export_status
                   FROM htr_model_evaluations ev
                   JOIN htr_dataset_exports e ON e.id = ev.evaluation_export_id
                   WHERE ev.model_id = %s
                   ORDER BY ev.evaluated_at DESC, ev.id DESC LIMIT 1""",
                (model_id,),
            ).fetchone()
            if evaluation is None or evaluation["export_status"] != "exported":
                raise HTTPException(status_code=409, detail="A current held-out test evaluation is required before validation")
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
