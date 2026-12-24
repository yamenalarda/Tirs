"""Server-executed held-out evaluation for private Kraken recognition models."""
from __future__ import annotations

import hashlib
import json
import os
import time
import xml.etree.ElementTree as ET
from pathlib import Path
from typing import Any

import psycopg
from psycopg.rows import dict_row

from app.htr_inference import _predict, _sha256
from app.htr_metrics import compute_cer_wer
from app.htr_storage import evaluation_root, resolve_model_key
from app.htr_training import _verify_export


PAGE_NS = "{http://schema.primaresearch.org/PAGE/gts/pagecontent/2019-07-15}"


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


def _claim_job() -> dict[str, Any] | None:
    with _connect() as connection:
        with connection.cursor() as cursor:
            cursor.execute(
                """UPDATE htr_model_evaluation_jobs
                   SET status = 'failed', error_code = 'worker_lease_expired',
                       completed_at = NOW(), updated_at = NOW()
                   WHERE status = 'running'
                     AND started_at < NOW() - INTERVAL '48 hours'"""
            )
            row = cursor.execute(
                """SELECT id FROM htr_model_evaluation_jobs
                   WHERE status = 'queued' ORDER BY created_at, id
                   FOR UPDATE SKIP LOCKED LIMIT 1"""
            ).fetchone()
            if row is None:
                return None
            claimed = cursor.execute(
                """UPDATE htr_model_evaluation_jobs
                   SET status = 'running', started_at = NOW(), updated_at = NOW()
                   WHERE id = %s AND status = 'queued'
                   RETURNING id, model_id, evaluation_export_id, requested_by""",
                (row["id"],),
            ).fetchone()
            return dict(claimed) if claimed else None


def _load_job(job_id: int) -> dict[str, Any]:
    with _connect() as connection:
        job = connection.execute(
            """SELECT j.id, j.model_id, j.evaluation_export_id, j.requested_by, j.status,
                      e.status AS export_status, e.export_key, e.manifest_sha256,
                      e.item_count, m.status AS model_status,
                      m.artifact_sha256, m.artifact_object_key,
                      m.training_export_id
               FROM htr_model_evaluation_jobs j
               JOIN htr_dataset_exports e ON e.id = j.evaluation_export_id
               JOIN htr_models m ON m.id = j.model_id
               WHERE j.id = %s""",
            (job_id,),
        ).fetchone()
        if job is None:
            raise ValueError("evaluation_job_not_found")
        if job["status"] != "running":
            raise PermissionError("evaluation_job_revoked")
        if job["export_status"] != "exported" or not job["export_key"] or not job["manifest_sha256"]:
            raise PermissionError("evaluation_export_revoked")
        if job["model_status"] != "candidate" or not job["artifact_object_key"]:
            raise PermissionError("evaluation_model_unavailable")
        eligible = connection.execute(
            """SELECT COUNT(*) AS count FROM htr_dataset_export_items i
               JOIN training_eligible_revisions v
                 ON v.revision_id = i.revision_id
                AND v.approval_id = i.training_approval_id
                AND v.transcription_license_id = i.transcription_license_id
               WHERE i.export_id = %s""",
            (job["evaluation_export_id"],),
        ).fetchone()["count"]
        overlap = connection.execute(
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
            (job["evaluation_export_id"], job["training_export_id"]),
        ).fetchone()
    if eligible != job["item_count"]:
        raise PermissionError("evaluation_training_rights_revoked")
    if overlap:
        raise PermissionError("held_out_manuscript_overlap")
    return dict(job)


def _parse_points(value: str) -> list[list[int]]:
    points = []
    for pair in value.split():
        x, y = pair.split(",", 1)
        points.append([int(x), int(y)])
    if len(points) < 2:
        raise ValueError("invalid_page_xml_geometry")
    return points


def _evaluate_page(page_xml: Path, image_path: Path, model_path: Path) -> list[dict[str, Any]]:
    root = ET.parse(page_xml).getroot()
    page = root.find(f".//{PAGE_NS}Page")
    if page is None:
        raise ValueError("page_xml_page_missing")
    lines = []
    references = []
    for index, line in enumerate(page.findall(f".//{PAGE_NS}TextLine"), start=1):
        baseline = line.find(f"{PAGE_NS}Baseline")
        coords = line.find(f"{PAGE_NS}Coords")
        unicode_node = line.find(f".//{PAGE_NS}TextEquiv/{PAGE_NS}Unicode")
        if baseline is None or coords is None or unicode_node is None or unicode_node.text is None:
            raise ValueError("held_out_line_missing_geometry_or_transcription")
        lines.append({
            "id": index,
            "baseline": _parse_points(baseline.get("points", "")),
            "polygon": _parse_points(coords.get("points", "")),
        })
        references.append(unicode_node.text)
    if not lines:
        raise ValueError("held_out_page_has_no_text_lines")
    predictions = _predict(image_path, model_path, lines)
    if len(predictions) != len(references):
        raise RuntimeError("held_out_prediction_count_mismatch")
    return [{"reference": reference, "hypothesis": prediction["text"]}
            for reference, prediction in zip(references, predictions, strict=True)]


def _aggregate(line_pairs: list[dict[str, str]]) -> dict[str, Any]:
    totals = {"character_errors": 0, "word_errors": 0,
              "character_count": 0, "word_count": 0}
    for pair in line_pairs:
        metrics = compute_cer_wer(pair["reference"], pair["hypothesis"], normalization="none")
        if metrics["cer"] is None or metrics["wer"] is None:
            raise ValueError("empty_reference_line_in_held_out_test")
        for key in totals:
            totals[key] += metrics[key]
    if totals["character_count"] < 1 or totals["word_count"] < 1:
        raise ValueError("held_out_test_has_no_reference_text")
    return {
        **totals,
        "cer": totals["character_errors"] / totals["character_count"],
        "wer": totals["word_errors"] / totals["word_count"],
        "line_count": len(line_pairs),
        "normalization": "none",
        "tokenization": "unicode-whitespace",
        "character_unit": "unicode-code-point",
    }


def _run(job: dict[str, Any]) -> dict[str, Any]:
    from app.htr_storage import resolve_export_key

    export_dir = resolve_export_key(job["export_key"])
    manifest, _ = _verify_export({**job, 'dataset_export_id': job['evaluation_export_id']}, export_dir)
    model_path = resolve_model_key(job["artifact_object_key"])
    if _sha256(model_path) != job["artifact_sha256"]:
        raise ValueError("model_artifact_integrity_failure")
    pairs = []
    test_items = [item for item in manifest["items"] if item.get("split") == "test"]
    if not test_items:
        raise ValueError("held_out_test_split_empty")
    for item in test_items:
        xml_path = (export_dir / item["page_xml"]).resolve()
        page = ET.parse(xml_path).getroot().find(f".//{PAGE_NS}Page")
        if page is None:
            raise ValueError("page_xml_page_missing")
        image_path = (xml_path.parent / page.get("imageFilename", "")).resolve()
        if not image_path.is_relative_to(export_dir) or _sha256(image_path) != item["image_sha256"]:
            raise ValueError("held_out_image_integrity_failure")
        pairs.extend(_evaluate_page(xml_path, image_path, model_path))
    metrics = _aggregate(pairs)
    report = {
        "schema": "tirs-htr-evaluation-v1",
        "model_id": job["model_id"],
        "evaluation_export_id": job["evaluation_export_id"],
        "dataset_manifest_sha256": job["manifest_sha256"],
        "held_out_split": "test",
        "test_manuscript_ids": sorted({int(item["manuscript_id"]) for item in test_items}),
        "test_page_count": len(test_items),
        "metrics": metrics,
        "method": "Kraken 7.3 RecognitionTaskModel predictions compared with reviewed PAGE XML Unicode",
        "normalization": "none; exact source Unicode code points retained",
    }
    return report


def process_one_job() -> bool:
    job = _claim_job()
    if job is None:
        return False
    try:
        job = _load_job(job["id"])
        report = _run(job)
        report_bytes = json.dumps(report, ensure_ascii=False, sort_keys=True, indent=2).encode("utf-8")
        root = evaluation_root()
        report_key = f"evaluation-{job['id']}.json"
        report_path = root / report_key
        temp_path = root / f".{report_key}.tmp"
        temp_path.write_bytes(report_bytes)
        os.replace(temp_path, report_path)
        report_hash = hashlib.sha256(report_bytes).hexdigest()
        metrics = report["metrics"]
        with _connect() as connection:
            with connection.cursor() as cursor:
                rights = cursor.execute(
                    """SELECT j.status, e.status AS export_status, m.status AS model_status,
                              m.artifact_object_key
                       FROM htr_model_evaluation_jobs j
                       JOIN htr_dataset_exports e ON e.id = j.evaluation_export_id
                       JOIN htr_models m ON m.id = j.model_id
                       WHERE j.id = %s FOR UPDATE OF j, e, m""",
                    (job["id"],),
                ).fetchone()
                if (rights is None or rights["status"] != "running"
                        or rights["export_status"] != "exported"
                        or rights["model_status"] != "candidate"
                        or not rights["artifact_object_key"]):
                    raise PermissionError("evaluation_rights_revoked_before_commit")
                evaluation = cursor.execute(
                    """INSERT INTO htr_model_evaluations
                       (model_id, evaluation_export_id, cer, wer, character_count,
                        word_count, metrics, evaluated_by)
                       VALUES (%s, %s, %s, %s, %s, %s, %s::jsonb, %s)
                       RETURNING id""",
                    (job["model_id"], job["evaluation_export_id"], metrics["cer"],
                     metrics["wer"], metrics["character_count"], metrics["word_count"],
                     json.dumps({**metrics, "source": "tirs_kraken_worker",
                                 "report_sha256": report_hash,
                                 "test_line_count": metrics["line_count"],
                                 "test_page_count": report["test_page_count"],
                                 "test_manuscript_count": len(report["test_manuscript_ids"]),
                                 "method": report["method"],
                                 "dataset_manifest_sha256": job["manifest_sha256"]}),
                     job["requested_by"]),
                ).fetchone()
                cursor.execute(
                    """UPDATE htr_model_evaluation_jobs
                       SET status = 'completed', evaluation_id = %s,
                           report_object_key = %s, report_sha256 = %s,
                           completed_at = NOW(), updated_at = NOW()
                       WHERE id = %s AND status = 'running'""",
                    (evaluation["id"], report_key, report_hash, job["id"]),
                )
                cursor.execute(
                    """INSERT INTO audit_events (actor_user_id, event_type, details)
                       VALUES (%s, 'htr.model_evaluation_completed', %s::jsonb)""",
                    (job["requested_by"], json.dumps({
                        "evaluation_job_id": job["id"], "model_id": job["model_id"],
                        "evaluation_id": evaluation["id"], "report_sha256": report_hash,
                        "cer": metrics["cer"], "wer": metrics["wer"],
                    })),
                )
    except PermissionError as exc:
        if report_path is not None:
            report_path.unlink(missing_ok=True)
        with _connect() as connection:
            connection.execute(
                """UPDATE htr_model_evaluation_jobs SET status = 'revoked',
                   error_code = %s, completed_at = NOW(), updated_at = NOW()
                   WHERE id = %s AND status = 'running'""",
                (str(exc)[:100], job["id"]),
            )
    except Exception as exc:
        if report_path is not None:
            report_path.unlink(missing_ok=True)
        with _connect() as connection:
            connection.execute(
                """UPDATE htr_model_evaluation_jobs SET status = 'failed',
                   error_code = %s, completed_at = NOW(), updated_at = NOW()
                   WHERE id = %s AND status = 'running'""",
                (type(exc).__name__[:80], job["id"]),
            )
    return True


def main() -> int:
    import argparse
    parser = argparse.ArgumentParser(description="Run private Tirs held-out HTR evaluations.")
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
