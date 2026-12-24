"""Rights-revocation cleanup for private HTR derivatives."""
from __future__ import annotations

import json
import os
import shutil
from typing import Any

import psycopg
from psycopg.rows import dict_row

from app.htr_storage import (
    evaluation_root, export_root, model_root, purge_export, purge_model,
    resolve_evaluation_key, resolve_export_key, resolve_model_key, training_root,
)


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


def purge_revoked_derivatives() -> dict[str, int]:
    counts = {"exports": 0, "models": 0, "training_runs": 0, "evaluation_reports": 0}
    with _connect() as connection:
        exports = connection.execute(
            "SELECT id, export_key FROM htr_dataset_exports WHERE status = 'revoked' AND export_key IS NOT NULL"
        ).fetchall()
        models = connection.execute(
            "SELECT id, artifact_object_key FROM htr_models WHERE status = 'revoked' AND artifact_object_key IS NOT NULL"
        ).fetchall()
        runs = connection.execute(
            """SELECT j.id FROM htr_training_jobs j
               JOIN htr_dataset_exports e ON e.id = j.dataset_export_id
               WHERE j.status = 'revoked' OR e.status = 'revoked'"""
        ).fetchall()
        reports = connection.execute(
            """SELECT id, report_object_key FROM htr_model_evaluation_jobs
               WHERE status IN ('revoked', 'failed')"""
        ).fetchall()

    for row in exports:
        purge_export(row["export_key"])
        with _connect() as connection:
            connection.execute(
                """UPDATE htr_dataset_exports SET export_key = NULL, purged_at = NOW()
                   WHERE id = %s AND status = 'revoked' AND export_key = %s""",
                (row["id"], row["export_key"]),
            )
        counts["exports"] += 1

    for row in models:
        purge_model(row["artifact_object_key"])
        with _connect() as connection:
            connection.execute(
                """UPDATE htr_models SET artifact_object_key = NULL
                   WHERE id = %s AND status = 'revoked' AND artifact_object_key = %s""",
                (row["id"], row["artifact_object_key"]),
            )
        counts["models"] += 1

    root = training_root()
    for row in runs:
        run_path = (root / f"run-{row['id']}").resolve()
        if run_path.is_relative_to(root) and run_path != root:
            shutil.rmtree(run_path, ignore_errors=True)
            counts["training_runs"] += 1

    for row in reports:
        report_key = row["report_object_key"] or f"evaluation-{row['id']}.json"
        target = resolve_evaluation_key(report_key)
        target.unlink(missing_ok=True)
        if row["report_object_key"]:
            with _connect() as connection:
                connection.execute(
                    """UPDATE htr_model_evaluation_jobs SET report_object_key = NULL
                       WHERE id = %s AND status IN ('revoked', 'failed') AND report_object_key = %s""",
                    (row["id"], row["report_object_key"]),
                )
        counts["evaluation_reports"] += 1
    return counts


def main() -> int:
    result = purge_revoked_derivatives()
    print(json.dumps(result, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
