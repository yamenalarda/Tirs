"""Private Kraken inference worker; predictions become unreviewed drafts only."""
from __future__ import annotations

import argparse
import hashlib
import json
import math
import os
import time
from typing import Any

import psycopg
from psycopg.rows import dict_row

from app.htr_storage import resolve_model_key
from app.storage import get_storage_backend


def _connect():
    url = os.environ.get("DIRECT_DATABASE_URL") or os.environ.get("DATABASE_URL")
    if not url:
        raise RuntimeError("DIRECT_DATABASE_URL or DATABASE_URL is not set")
    return psycopg.connect(
        url.replace("postgresql+psycopg://", "postgresql://", 1),
        row_factory=dict_row,
        connect_timeout=10,
        prepare_threshold=None,
    )


def _sha256(path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _claim_job() -> dict[str, Any] | None:
    with _connect() as connection:
        with connection.cursor() as cursor:
            cursor.execute(
                """UPDATE htr_inference_jobs
                   SET status = 'failed', error_code = 'worker_lease_expired',
                       completed_at = NOW(), updated_at = NOW()
                   WHERE status = 'running'
                     AND started_at < NOW() - INTERVAL '6 hours'"""
            )
            row = cursor.execute(
                """SELECT id FROM htr_inference_jobs
                   WHERE status = 'queued'
                   ORDER BY created_at, id
                   FOR UPDATE SKIP LOCKED LIMIT 1"""
            ).fetchone()
            if row is None:
                return None
            claimed = cursor.execute(
                """UPDATE htr_inference_jobs
                   SET status = 'running', started_at = NOW(), updated_at = NOW()
                   WHERE id = %s AND status = 'queued'
                   RETURNING id, page_id, model_id, requested_by""",
                (row["id"],),
            ).fetchone()
            return dict(claimed) if claimed else None


def _load_job_inputs(job_id: int) -> dict[str, Any]:
    with _connect() as connection:
        row = connection.execute(
            """SELECT j.id, j.page_id, j.model_id, j.requested_by, j.status,
                      p.image_object_key, p.image_sha256, p.record_status,
                      l.id AS license_id, l.review_status AS license_review_status,
                      l.allows_processing, m.status AS model_status,
                      m.artifact_sha256, m.artifact_object_key
               FROM htr_inference_jobs j
               JOIN manuscript_pages p ON p.id = j.page_id
               JOIN licenses l ON l.id = p.license_id
               JOIN htr_models m ON m.id = j.model_id
               WHERE j.id = %s""",
            (job_id,),
        ).fetchone()
    if row is None:
        raise ValueError("job_not_found")
    if row["status"] != "running":
        raise PermissionError("job_revoked")
    if (row["record_status"] != "published"
            or row["license_review_status"] != "verified"
            or not row["allows_processing"]):
        raise PermissionError("processing_rights_revoked")
    if row["model_status"] != "validated" or not row["artifact_object_key"]:
        raise PermissionError("model_not_available")
    return dict(row)


def _confidence_provenance(confidences):
    if confidences is None:
        return None, [], None
    try:
        values = [float(value) for value in confidences]
    except (TypeError, ValueError):
        return None, [], None
    if not values or not all(math.isfinite(value) and 0.0 <= value <= 1.0 for value in values):
        return None, [], None
    return (
        sum(values) / len(values),
        values,
        "mean_kraken_decoder_output_confidence_uncalibrated",
    )


def _predict(image_path, model_path, lines):
    from PIL import Image
    from kraken.containers import BaselineLine, Segmentation
    from kraken.configs import RecognitionInferenceConfig
    from kraken.tasks import RecognitionTaskModel

    image = Image.open(image_path)
    image.load()
    image = image.convert("RGB")
    geometry = []
    for line in lines:
        baseline = line["baseline"] if isinstance(line["baseline"], list) else json.loads(line["baseline"])
        polygon = line["polygon"] if isinstance(line["polygon"], list) else json.loads(line["polygon"])
        geometry.append(BaselineLine(
            baseline=[tuple(point) for point in baseline],
            boundary=[tuple(point) for point in polygon],
            text="",
        ))
    segmentation = Segmentation(lines=geometry)
    model = RecognitionTaskModel.load_model(str(model_path))
    config = RecognitionInferenceConfig()
    records = list(model.predict(image, segmentation, config))
    if len(records) != len(lines):
        raise RuntimeError("kraken_line_count_mismatch")
    output = []
    for line, record in zip(lines, records, strict=True):
        prediction = getattr(record, "prediction", None)
        if not isinstance(prediction, str) or not prediction:
            raise RuntimeError("kraken_empty_prediction")
        confidence, raw_confidences, confidence_method = _confidence_provenance(
            getattr(record, "confidences", None)
        )
        cuts = getattr(record, "cuts", None) or []
        normalized_cuts = []
        for cut in cuts:
            if isinstance(cut, (list, tuple)):
                normalized_cuts.append([int(value) for value in cut])
            else:
                normalized_cuts.append(int(cut))
        output.append({
            "line_id": line["id"], "text": prediction, "confidence": confidence,
            "raw_confidences": raw_confidences, "cuts": normalized_cuts,
            "confidence_method": confidence_method,
        })
    return output


def _complete_job(job: dict[str, Any], predictions: list[dict[str, Any]]) -> None:
    with _connect() as connection:
        with connection.cursor() as cursor:
            # Re-check processing permission and model validity after inference.
            rights = cursor.execute(
                """SELECT j.status, p.record_status, l.review_status,
                          l.allows_processing, m.status AS model_status,
                          m.artifact_object_key
                   FROM htr_inference_jobs j
                   JOIN manuscript_pages p ON p.id = j.page_id
                   JOIN licenses l ON l.id = p.license_id
                   JOIN htr_models m ON m.id = j.model_id
                   WHERE j.id = %s FOR UPDATE OF j, l, m""",
                (job["id"],),
            ).fetchone()
            if (rights is None or rights["status"] != "running"
                    or rights["record_status"] != "published"
                    or rights["review_status"] != "verified"
                    or not rights["allows_processing"]
                    or rights["model_status"] != "validated"
                    or not rights["artifact_object_key"]):
                cursor.execute(
                    """UPDATE htr_inference_jobs
                       SET status = 'revoked', completed_at = NOW(), updated_at = NOW()
                       WHERE id = %s AND status = 'running'""",
                    (job["id"],),
                )
                return
            revision_ids = []
            for prediction in predictions:
                line = cursor.execute(
                    """SELECT pl.id FROM page_lines pl
                       WHERE pl.id = %s AND pl.page_id = %s
                         AND pl.review_status = 'reviewed'
                       FOR UPDATE""",
                    (prediction["line_id"], job["page_id"]),
                ).fetchone()
                if line is None:
                    raise PermissionError("line_geometry_changed")
                next_number = cursor.execute(
                    """SELECT COALESCE(MAX(revision_number), 0) + 1 AS next
                       FROM transcription_revisions WHERE page_line_id = %s""",
                    (prediction["line_id"],),
                ).fetchone()["next"]
                revision = cursor.execute(
                    """INSERT INTO transcription_revisions
                       (page_line_id, revision_number, text_syriac, origin,
                        review_status, created_by, htr_model_id, htr_confidence,
                        htr_raw_confidences, htr_cuts, htr_confidence_method)
                       VALUES (%s, %s, %s, 'htr', 'unreviewed', %s, %s, %s,
                               %s::jsonb, %s::jsonb, %s)
                       RETURNING id""",
                    (prediction["line_id"], next_number, prediction["text"],
                     str(job["requested_by"]), job["model_id"], prediction["confidence"],
                     json.dumps(prediction.get("raw_confidences", [])),
                     json.dumps(prediction.get("cuts", [])),
                     prediction.get("confidence_method")),
                ).fetchone()
                revision_ids.append(revision["id"])
            cursor.execute(
                """UPDATE htr_inference_jobs
                   SET status = 'completed', result_revision_ids = %s::jsonb,
                       completed_at = NOW(), updated_at = NOW()
                   WHERE id = %s AND status = 'running'""",
                (json.dumps(revision_ids), job["id"]),
            )
            cursor.execute(
                """INSERT INTO audit_events (actor_user_id, event_type, details)
                   VALUES (%s, 'htr.inference_completed', %s::jsonb)""",
                (job["requested_by"], json.dumps({"job_id": job["id"], "model_id": job["model_id"],
                                                   "page_id": job["page_id"], "revision_ids": revision_ids})),
            )


def process_one_job() -> bool:
    job = _claim_job()
    if job is None:
        return False
    try:
        inputs = _load_job_inputs(job["id"])
        storage = get_storage_backend()
        image_path = storage.resolve(inputs["image_object_key"])
        if _sha256(image_path) != inputs["image_sha256"]:
            raise RuntimeError("source_image_integrity_failure")
        model_path = resolve_model_key(inputs["artifact_object_key"])
        if _sha256(model_path) != inputs["artifact_sha256"]:
            raise RuntimeError("model_artifact_integrity_failure")
        with _connect() as connection:
            lines = connection.execute(
                """SELECT id, line_number, baseline, polygon FROM page_lines
                   WHERE page_id = %s AND review_status = 'reviewed'
                   ORDER BY line_number, id""",
                (job["page_id"],),
            ).fetchall()
        if not lines:
            raise RuntimeError("no_expert_reviewed_line_geometry")
        predictions = _predict(image_path, model_path, lines)
        _complete_job(job, predictions)
    except PermissionError as exc:
        with _connect() as connection:
            connection.execute(
                """UPDATE htr_inference_jobs SET status = 'revoked',
                   error_code = %s, completed_at = NOW(), updated_at = NOW()
                   WHERE id = %s AND status = 'running'""",
                (str(exc)[:80], job["id"]),
            )
    except Exception as exc:
        with _connect() as connection:
            connection.execute(
                """UPDATE htr_inference_jobs SET status = 'failed',
                   error_code = %s, completed_at = NOW(), updated_at = NOW()
                   WHERE id = %s AND status = 'running'""",
                (type(exc).__name__[:80], job["id"]),
            )
    return True


def main() -> int:
    parser = argparse.ArgumentParser(description="Run private Tirs Kraken inference jobs.")
    parser.add_argument("command", choices=("worker",))
    parser.add_argument("--poll-seconds", type=float, default=5.0)
    args = parser.parse_args()
    if args.poll_seconds < 0.5 or args.poll_seconds > 60:
        parser.error("--poll-seconds must be between 0.5 and 60")
    while True:
        if not process_one_job():
            time.sleep(args.poll_seconds)


if __name__ == "__main__":
    raise SystemExit(main())
