"""Isolated Kraken 7.3 recognition training worker.

Training uses only the immutable train/validation splits. The held-out test split
is compiled and evaluated after training, never passed to the training command.
"""
from __future__ import annotations

import argparse
import hashlib
import importlib.metadata
import json
import os
import shutil
import subprocess
import time
import xml.etree.ElementTree as ET
from pathlib import Path
from typing import Any
from uuid import uuid4

import psycopg
from psycopg.rows import dict_row

from app.htr_storage import model_root, resolve_export_key, training_root
from app.htr_provenance import approval_snapshot_sha256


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


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _claim_job() -> dict[str, Any] | None:
    with _connect() as connection:
        with connection.cursor() as cursor:
            cursor.execute(
                """UPDATE htr_training_jobs
                   SET status = 'failed', error_code = 'worker_lease_expired',
                       completed_at = NOW(), updated_at = NOW()
                   WHERE status = 'running'
                     AND started_at < NOW() - INTERVAL '72 hours'"""
            )
            row = cursor.execute(
                """SELECT id FROM htr_training_jobs
                   WHERE status = 'queued'
                   ORDER BY created_at, id
                   FOR UPDATE SKIP LOCKED LIMIT 1"""
            ).fetchone()
            if row is None:
                return None
            claimed = cursor.execute(
                """UPDATE htr_training_jobs
                   SET status = 'running', started_at = NOW(), updated_at = NOW()
                   WHERE id = %s AND status = 'queued'
                   RETURNING id, dataset_export_id, requested_by, model_name,
                             model_version, artifact_license, architecture,
                             epochs, batch_size, seed""",
                (row["id"],),
            ).fetchone()
            return dict(claimed) if claimed else None


def _load_job(job_id: int) -> dict[str, Any]:
    with _connect() as connection:
        job = connection.execute(
            """SELECT j.id, j.dataset_export_id, j.requested_by, j.model_name,
                      j.model_version, j.artifact_license, j.architecture,
                      j.epochs, j.batch_size, j.seed, j.status,
                      e.status AS dataset_status, e.export_key,
                      e.manifest_sha256, e.item_count
               FROM htr_training_jobs j
               JOIN htr_dataset_exports e ON e.id = j.dataset_export_id
               WHERE j.id = %s""",
            (job_id,),
        ).fetchone()
        if job is None:
            raise ValueError("training_job_not_found")
        if job["status"] != "running":
            raise PermissionError("training_job_revoked")
        if job["dataset_status"] != "exported" or not job["export_key"] or not job["manifest_sha256"]:
            raise PermissionError("training_dataset_not_exported")
        counts = connection.execute(
            """SELECT split, COUNT(*) AS item_count
               FROM htr_dataset_export_items WHERE export_id = %s
               GROUP BY split""",
            (job["dataset_export_id"],),
        ).fetchall()
        eligible_rows = connection.execute(
            """SELECT i.approval_snapshot_sha256, tr.id, tr.revision_number, tr.text_syriac,
                      p.id AS page_id, p.image_sha256, p.license_id,
                      tr.transcription_license_id, pl.baseline, pl.polygon
               FROM htr_dataset_export_items i
               JOIN training_eligible_revisions v
                 ON v.revision_id = i.revision_id
                AND v.approval_id = i.training_approval_id
                AND v.approval_event_id = i.training_approval_event_id
                AND v.approval_snapshot_sha256 = i.approval_snapshot_sha256
                AND v.transcription_license_id = i.transcription_license_id
               JOIN transcription_revisions tr ON tr.id = i.revision_id
               JOIN page_lines pl ON pl.id = tr.page_line_id
               JOIN manuscript_pages p ON p.id = i.page_id AND p.id = pl.page_id
               JOIN manuscripts m ON m.id = p.manuscript_id
               WHERE i.export_id = %s
                 AND cardinality(m.dialect_codes) > 0
                     AND NOT EXISTS (
                       SELECT 1 FROM unnest(m.dialect_codes) AS dialect(code)
                       WHERE dialect.code IS NULL
                          OR lower(btrim(dialect.code)) NOT IN ('cpa', 'christian-palestinian-aramaic')
                   )""",
            (job["dataset_export_id"],),
        ).fetchall()
    split_counts = {row["split"]: row["item_count"] for row in counts}
    if len(eligible_rows) != job["item_count"]:
        raise PermissionError("training_rights_changed")
    for row in eligible_rows:
        digest = approval_snapshot_sha256(dict(row))
        if digest != row["approval_snapshot_sha256"]:
            raise PermissionError("approved_source_snapshot_changed")
    if any(split_counts.get(split, 0) < 1 for split in ("train", "validation", "test")):
        raise ValueError("all_three_manuscript_splits_are_required")
    return {**dict(job), "split_counts": split_counts}


def _safe_manifest_paths(root: Path, manifest: dict[str, Any]) -> dict[str, list[Path]]:
    splits = manifest.get("splits")
    if not isinstance(splits, dict):
        raise ValueError("invalid_dataset_manifest")
    result: dict[str, list[Path]] = {}
    for split in ("train", "validation", "test"):
        entries = splits.get(split)
        if not isinstance(entries, list) or not entries:
            raise ValueError(f"empty_{split}_split")
        paths = []
        for relative in entries:
            if not isinstance(relative, str) or not relative:
                raise ValueError("invalid_manifest_path")
            path = (root / relative).resolve()
            if not path.is_relative_to(root) or not path.is_file():
                raise ValueError("manifest_path_missing_or_outside_export")
            paths.append(path)
        result[split] = paths
    return result


def _run(command: list[str], cwd: Path, log_path: Path, timeout: int = 43200) -> str:
    result = subprocess.run(
        command, cwd=cwd, capture_output=True, text=True, timeout=timeout,
        check=False, env={**os.environ, "PYTHONUNBUFFERED": "1"},
    )
    output = (result.stdout or "") + "\n" + (result.stderr or "")
    log_path.write_text(output, encoding="utf-8", errors="replace")
    if result.returncode != 0:
        raise RuntimeError(f"kraken_command_failed_{Path(command[0]).name}_{result.returncode}")
    return output


def _compile_split(xml_paths: list[Path], output: Path, cwd: Path) -> Path:
    if not xml_paths:
        raise ValueError("empty_split")
    _run(["ketos", "compile", "-f", "xml", "-o", str(output), *[str(p) for p in xml_paths]],
         cwd, cwd / f"compile-{output.stem}.log")
    if not output.is_file() or output.stat().st_size == 0:
        raise RuntimeError("compiled_dataset_missing")
    return output


def _experiment(job: dict[str, Any], run_dir: Path, train_manifest: Path, validation_manifest: Path) -> dict[str, Any]:
    train: dict[str, Any] = {
        "arch": job["architecture"],
        "training_data": [str(train_manifest)],
        "evaluation_data": [str(validation_manifest)],
        "format_type": "binary",
        "checkpoint_path": str(run_dir / "checkpoints"),
        "weights_format": "safetensors",
        "epochs": job["epochs"],
        "quit": "fixed",
        "base_dir": "R",
        "normalize_whitespace": False,
        "augment": True,
        "batch_size": job["batch_size"],
    }
    if job["architecture"] == "ppocrv6":
        train["variant"] = "small"
    return {
        "device": "auto",
        "num_workers": 2,
        "num_threads": 1,
        "seed": job["seed"],
        "deterministic": True,
        "train": train,
    }


def _verify_export(job: dict[str, Any], export_dir: Path) -> tuple[dict[str, Any], dict[str, list[Path]]]:
    manifest_path = export_dir / "manifest.json"
    manifest_bytes = manifest_path.read_bytes()
    if hashlib.sha256(manifest_bytes).hexdigest() != job["manifest_sha256"]:
        raise ValueError("dataset_manifest_integrity_failure")
    manifest = json.loads(manifest_bytes)
    if manifest.get("export_id") != job["dataset_export_id"]:
        raise ValueError("dataset_manifest_export_mismatch")
    if manifest.get("text_direction") != "right-to-left":
        raise ValueError("unexpected_dataset_text_direction")
    if manifest.get("item_count") != job["item_count"]:
        raise ValueError("dataset_manifest_line_count_mismatch")
    split_paths = _safe_manifest_paths(export_dir, manifest)
    items = manifest.get("items")
    if not isinstance(items, list) or len(items) != manifest.get("page_count"):
        raise ValueError("dataset_manifest_page_count_mismatch")
    listed_entries = [path.relative_to(export_dir).as_posix()
                      for paths in split_paths.values() for path in paths]
    listed_paths = set(listed_entries)
    if len(listed_entries) != len(listed_paths):
        raise ValueError("duplicate_page_xml_across_splits")
    item_paths = set()
    manuscript_splits: dict[int, str] = {}
    total_lines = 0
    namespace = "{http://schema.primaresearch.org/PAGE/gts/pagecontent/2019-07-15}"
    for item in items:
        relative_xml = item.get("page_xml")
        split = item.get("split")
        if not isinstance(relative_xml, str) or split not in split_paths:
            raise ValueError("invalid_manifest_item")
        if not relative_xml.startswith(f"{split}/"):
            raise ValueError("page_xml_in_wrong_split_directory")
        if relative_xml in item_paths or relative_xml not in listed_paths:
            raise ValueError("duplicate_or_unlisted_page_xml")
        item_paths.add(relative_xml)
        manuscript_id = int(item["manuscript_id"])
        previous_split = manuscript_splits.setdefault(manuscript_id, split)
        if previous_split != split:
            raise ValueError("manuscript_split_leakage")
        line_count = int(item["line_count"])
        if line_count < 1:
            raise ValueError("empty_page_xml_item")
        total_lines += line_count
        xml_path = (export_dir / relative_xml).resolve()
        if not xml_path.is_relative_to(export_dir) or _sha256(xml_path) != item["page_xml_sha256"]:
            raise ValueError("page_xml_integrity_failure")
        page_root = ET.parse(xml_path).getroot()
        page_node = page_root.find(f".//{namespace}Page")
        if page_node is None or not page_node.get("imageFilename"):
            raise ValueError("page_xml_image_reference_missing")
        xml_line_count = len(page_node.findall(f".//{namespace}TextLine"))
        if xml_line_count != line_count:
            raise ValueError("page_xml_line_count_mismatch")
        image_path = (xml_path.parent / page_node.get("imageFilename")).resolve()
        if not image_path.is_relative_to(export_dir) or not image_path.is_file():
            raise ValueError("page_image_missing_or_outside_export")
        if _sha256(image_path) != item["image_sha256"]:
            raise ValueError("page_image_integrity_failure")
    if item_paths != listed_paths or total_lines != job["item_count"]:
        raise ValueError("dataset_manifest_contents_mismatch")
    if not (export_dir / "DATA_RIGHTS.txt").is_file():
        raise ValueError("dataset_rights_notice_missing")
    return manifest, split_paths


def _find_best_weights(checkpoint_dir: Path) -> Path:
    candidates = list(checkpoint_dir.rglob("*.safetensors"))
    best = [path for path in candidates if "best" in path.name.lower()]
    selected = best if len(best) == 1 else candidates
    if len(selected) != 1:
        raise RuntimeError("kraken_best_weights_missing_or_ambiguous")
    return selected[0]


def _register_model(job: dict[str, Any], artifact: Path, metadata: dict[str, Any]) -> dict[str, Any]:
    engine_version = importlib.metadata.version("kraken")
    object_key = f"trained-{uuid4().hex}.safetensors"
    root = model_root()
    final_path = root / object_key
    temp_path = root / f".{object_key}.tmp"
    shutil.copyfile(artifact, temp_path)
    artifact_hash = _sha256(temp_path)
    os.replace(temp_path, final_path)
    try:
        with _connect() as connection:
            with connection.cursor() as cursor:
                dataset = cursor.execute(
                    "SELECT status FROM htr_dataset_exports WHERE id = %s FOR UPDATE",
                    (job["dataset_export_id"],),
                ).fetchone()
                training_job = cursor.execute(
                    "SELECT status FROM htr_training_jobs WHERE id = %s FOR UPDATE",
                    (job["id"],),
                ).fetchone()
                eligible_rows = cursor.execute(
                    """SELECT i.approval_snapshot_sha256, tr.id, tr.revision_number,
                              tr.text_syriac, p.id AS page_id, p.image_sha256,
                              p.license_id, tr.transcription_license_id,
                              pl.baseline, pl.polygon
                       FROM htr_dataset_export_items i
                       JOIN training_eligible_revisions v
                         ON v.revision_id = i.revision_id
                        AND v.approval_id = i.training_approval_id
                        AND v.approval_event_id = i.training_approval_event_id
                        AND v.approval_snapshot_sha256 = i.approval_snapshot_sha256
                        AND v.transcription_license_id = i.transcription_license_id
                       JOIN transcription_revisions tr ON tr.id = i.revision_id
                       JOIN page_lines pl ON pl.id = tr.page_line_id
                       JOIN manuscript_pages p ON p.id = i.page_id AND p.id = pl.page_id
                       WHERE i.export_id = %s""",
                    (job["dataset_export_id"],),
                ).fetchall()
                sources_match = len(eligible_rows) == job["item_count"]
                for row in eligible_rows:
                    if approval_snapshot_sha256(dict(row)) != row["approval_snapshot_sha256"]:
                        sources_match = False
                        break
                if (dataset is None or dataset["status"] != "exported"
                        or training_job is None or training_job["status"] != "running"
                        or not sources_match):
                    raise PermissionError("training_rights_revoked_before_model_registration")
                model = cursor.execute(
                    """INSERT INTO htr_models
                       (model_name, model_version, engine_name, engine_version,
                        artifact_sha256, artifact_license, training_export_id,
                        status, created_by, artifact_object_key)
                       VALUES (%s, %s, 'kraken', %s, %s, %s, %s,
                               'candidate', %s, %s)
                       RETURNING id, model_name, model_version, status,
                                 artifact_sha256, artifact_object_key""",
                    (job["model_name"], job["model_version"], engine_version,
                     artifact_hash, job["artifact_license"], job["dataset_export_id"],
                     job["requested_by"], object_key),
                ).fetchone()
                metadata = {**metadata, "artifact_sha256": artifact_hash,
                            "artifact_object_key": object_key, "engine_version": engine_version}
                cursor.execute(
                    """UPDATE htr_training_jobs
                       SET status = 'completed', model_id = %s,
                           output_metadata = %s::jsonb,
                           completed_at = NOW(), updated_at = NOW()
                       WHERE id = %s AND status = 'running'""",
                    (model["id"], json.dumps(metadata), job["id"]),
                )
                cursor.execute(
                    """INSERT INTO audit_events (actor_user_id, event_type, details)
                       VALUES (%s, 'htr.training_completed', %s::jsonb)""",
                    (job["requested_by"], json.dumps({
                        "training_job_id": job["id"], "model_id": model["id"],
                        "dataset_export_id": job["dataset_export_id"],
                        "artifact_sha256": artifact_hash,
                        "test_report_sha256": metadata["test_report_sha256"],
                    })),
                )
                return dict(model)
    except Exception:
        temp_path.unlink(missing_ok=True)
        final_path.unlink(missing_ok=True)
        raise


def process_one_job() -> bool:
    job = _claim_job()
    if job is None:
        return False
    run_dir = training_root() / f"run-{job['id']}"
    run_dir.mkdir(parents=True, exist_ok=True)
    try:
        job = _load_job(job["id"])
        export_dir = resolve_export_key(job["export_key"])
        manifest, split_paths = _verify_export(job, export_dir)
        train_arrow = _compile_split(split_paths["train"], run_dir / "train.arrow", run_dir)
        validation_arrow = _compile_split(split_paths["validation"], run_dir / "validation.arrow", run_dir)
        test_arrow = _compile_split(split_paths["test"], run_dir / "test.arrow", run_dir)
        train_list = run_dir / "train.lst"
        validation_list = run_dir / "validation.lst"
        test_list = run_dir / "test.lst"
        train_list.write_text(str(train_arrow) + "\n", encoding="utf-8")
        validation_list.write_text(str(validation_arrow) + "\n", encoding="utf-8")
        test_list.write_text(str(test_arrow) + "\n", encoding="utf-8")
        config = _experiment(job, run_dir, train_list, validation_list)
        config_path = run_dir / "experiment.yaml"
        config_bytes = json.dumps(config, ensure_ascii=False, sort_keys=True, indent=2).encode("utf-8")
        config_path.write_bytes(config_bytes)
        _run(["ketos", "--config", str(config_path), "train"], run_dir, run_dir / "training.log")
        weights = _find_best_weights(run_dir / "checkpoints")
        test_output = _run(
            ["ketos", "test", "-m", str(weights), "-e", str(test_list),
             "-f", "binary", "--base-dir", "R"],
            run_dir, run_dir / "test_report.txt",
        )
        report_hash = _sha256(run_dir / "test_report.txt")
        metadata = {
            "architecture": job["architecture"],
            "epochs_requested": job["epochs"],
            "batch_size": job["batch_size"],
            "seed": job["seed"],
            "dataset_manifest_sha256": job["manifest_sha256"],
            "training_page_count": len(split_paths["train"]),
            "validation_page_count": len(split_paths["validation"]),
            "test_page_count": len(split_paths["test"]),
            "test_report_sha256": report_hash,
            "test_report_path": f"run-{job['id']}/test_report.txt",
            "experiment_sha256": hashlib.sha256(config_bytes).hexdigest(),
            "kraken_test_exit_code": 0,
            "test_output_tail": test_output[-4000:],
            "test_split_used_for_training": False,
            "text_normalization": "not configured; source code points preserved",
            "base_direction": "R",
        }
        _register_model(job, weights, metadata)
    except PermissionError as exc:
        with _connect() as connection:
            connection.execute(
                """UPDATE htr_training_jobs SET status = 'revoked',
                   error_code = %s, completed_at = NOW(), updated_at = NOW()
                   WHERE id = %s AND status = 'running'""",
                (str(exc)[:100], job["id"]),
            )
        shutil.rmtree(run_dir, ignore_errors=True)
    except Exception as exc:
        with _connect() as connection:
            connection.execute(
                """UPDATE htr_training_jobs SET status = 'failed',
                   error_code = %s, completed_at = NOW(), updated_at = NOW()
                   WHERE id = %s AND status = 'running'""",
                (type(exc).__name__[:80], job["id"]),
            )
    return True


def main() -> int:
    parser = argparse.ArgumentParser(description="Run private Tirs Kraken recognition training jobs.")
    parser.add_argument("command", choices=("worker",))
    parser.add_argument("--poll-seconds", type=float, default=10.0)
    args = parser.parse_args()
    if args.poll_seconds < 1 or args.poll_seconds > 120:
        parser.error("--poll-seconds must be between 1 and 120")
    while True:
        if not process_one_job():
            time.sleep(args.poll_seconds)


if __name__ == "__main__":
    raise SystemExit(main())
