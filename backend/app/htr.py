"""Rights-gated HTR dataset approvals and immutable dataset snapshots."""
from __future__ import annotations

import hashlib
from typing import Any

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field

from app.auth import _audit, _connect, require_roles
from app.htr_storage import purge_export
from app.htr_provenance import approval_snapshot_sha256 as build_approval_snapshot_sha256

router = APIRouter(prefix="/api/v1", tags=["handwritten text recognition"])
EXPERT_ROLES = ("expert", "admin")


class TrainingApprovalInput(BaseModel):
    approval_note: str = Field(min_length=10, max_length=2000)


class DatasetExportInput(BaseModel):
    dataset_name: str = Field(min_length=3, max_length=120, pattern=r"^[A-Za-z0-9][A-Za-z0-9._-]*$")
    dataset_version: str = Field(min_length=1, max_length=40, pattern=r"^[A-Za-z0-9][A-Za-z0-9._-]*$")




def _purge_revoked_export(cursor, export_id: int, export_key: str | None) -> bool:
    if not export_key:
        return False
    try:
        purge_export(export_key)
    except (OSError, ValueError):
        return False
    cursor.execute(
        """UPDATE htr_dataset_exports SET export_key = NULL, purged_at = NOW()
           WHERE id = %s AND status = 'revoked' AND export_key = %s""",
        (export_id, export_key),
    )
    return True


def _assign_manuscript_splits(manuscript_ids: list[int]) -> dict[int, str]:
    """Assign stable hash-ranked manuscript groups with all three splits populated."""
    ordered = sorted(
        set(manuscript_ids),
        key=lambda manuscript_id: hashlib.sha256(
            f"tirs-m5:{manuscript_id}".encode()
        ).digest(),
    )
    count = len(ordered)
    if count < 3:
        # Preserve draft snapshots for small corpora; workers block training until
        # all three independent manuscript-level splits are populated.
        return {manuscript_id: "train" for manuscript_id in ordered}
    train_count = max(1, int(count * 0.8))
    validation_count = max(1, int(count * 0.1))
    if train_count + validation_count >= count:
        train_count = count - 2
        validation_count = 1
    result = {}
    for index, manuscript_id in enumerate(ordered):
        if index < train_count:
            result[manuscript_id] = "train"
        elif index < train_count + validation_count:
            result[manuscript_id] = "validation"
        else:
            result[manuscript_id] = "test"
    return result



@router.get("/expert/htr/training-licenses")
def list_htr_training_licenses(
    user: dict[str, Any] = Depends(require_roles("researcher", "expert", "admin")),
):
    with _connect() as connection:
        rows = connection.execute(
            """SELECT id, license_code, name, rights_holder, license_uri,
                      attribution_required
               FROM licenses
               WHERE review_status = 'verified' AND allows_training = TRUE
               ORDER BY name, id"""
        ).fetchall()
    return [dict(row) for row in rows]


@router.post("/expert/transcriptions/{revision_id}/training-approval", status_code=201)
def approve_revision_for_training(
    revision_id: int,
    payload: TrainingApprovalInput,
    user: dict[str, Any] = Depends(require_roles(*EXPERT_ROLES)),
):
    with _connect() as connection:
        with connection.cursor() as cursor:
            revision = cursor.execute(
                """SELECT tr.id, tr.revision_number, tr.text_syriac,
                          tr.created_by, tr.reviewed_by, tr.review_status,
                          tr.transcription_license_id,
                          pl.review_status AS line_review_status, pl.baseline, pl.polygon,
                          p.id AS page_id, p.image_sha256, p.record_status, p.license_id,
                          l.review_status AS license_review_status, l.allows_training,
                          tl.review_status AS transcription_license_review_status,
                          tl.allows_training AS transcription_allows_training
                   FROM transcription_revisions tr
                   JOIN page_lines pl ON pl.id = tr.page_line_id
                   JOIN manuscript_pages p ON p.id = pl.page_id
                   JOIN licenses l ON l.id = p.license_id
                   JOIN licenses tl ON tl.id = tr.transcription_license_id
                   WHERE tr.id = %s
                   FOR UPDATE OF tr, pl, p, l, tl""",
                (revision_id,),
            ).fetchone()
            if revision is None:
                raise HTTPException(status_code=404, detail="Transcription revision not found")
            if revision["review_status"] != "reviewed" or revision["line_review_status"] != "reviewed":
                raise HTTPException(status_code=409, detail="Transcription and line geometry must be reviewed first")
            if (
                revision["record_status"] != "published"
                or revision["license_review_status"] != "verified"
                or not revision["allows_training"]
                or revision["transcription_license_id"] is None
                or revision["transcription_license_review_status"] != "verified"
                or not revision["transcription_allows_training"]
            ):
                raise HTTPException(status_code=403, detail="Verified training permission is required separately for the page image and transcription")
            if str(revision["created_by"]) == str(user["id"]) or revision["reviewed_by"] == user["id"]:
                raise HTTPException(status_code=403, detail="Training approval must be independent of the author and transcription reviewer")
            approval_snapshot_sha256 = build_approval_snapshot_sha256(dict(revision))
            existing = cursor.execute(
                """SELECT approval_status, approval_snapshot_sha256
                   FROM expert_training_approvals WHERE revision_id = %s FOR UPDATE""",
                (revision_id,),
            ).fetchone()
            if existing and existing["approval_status"] == "active" and existing["approval_snapshot_sha256"]:
                raise HTTPException(status_code=409, detail="An active training approval already exists")
            if existing:
                approval = cursor.execute(
                    """UPDATE expert_training_approvals
                       SET expert_identifier = %s, approval_note = %s,
                           approved_by_user_id = %s, approval_status = 'active',
                           approval_snapshot_sha256 = %s,
                           approved_at = NOW(), revoked_at = NULL
                       WHERE revision_id = %s
                       RETURNING id, revision_id, approved_by_user_id, approved_at,
                                 approval_snapshot_sha256""",
                    (user["email"], payload.approval_note, user["id"], approval_snapshot_sha256, revision_id),
                ).fetchone()
            else:
                approval = cursor.execute(
                    """INSERT INTO expert_training_approvals
                       (revision_id, expert_identifier, approval_note, approved_by_user_id,
                        approval_snapshot_sha256)
                       VALUES (%s, %s, %s, %s, %s)
                       RETURNING id, revision_id, approved_by_user_id, approved_at,
                                 approval_snapshot_sha256""",
                    (revision_id, user["email"], payload.approval_note, user["id"], approval_snapshot_sha256),
                ).fetchone()
            _audit(cursor, user["id"], "htr.training_approved", None,
                   {"revision_id": revision_id, "page_id": revision["page_id"],
                    "license_id": revision["license_id"],
                    "approval_snapshot_sha256": approval_snapshot_sha256})
    return dict(approval)


@router.get("/expert/transcriptions/{revision_id}/training-approval-events")
def list_training_approval_events(
    revision_id: int,
    user: dict[str, Any] = Depends(require_roles(*EXPERT_ROLES)),
):
    with _connect() as connection:
        rows = connection.execute(
            """SELECT event.id, event.approval_id, event.revision_id, event.event_type,
                      event.approval_status, event.approval_snapshot_sha256,
                      event.approved_by_user_id, event.expert_identifier,
                      event.approval_note, event.approved_at, event.revoked_at,
                      event.occurred_at
               FROM htr_training_approval_events event
               WHERE event.revision_id = %s
               ORDER BY event.id""",
            (revision_id,),
        ).fetchall()
    return [dict(row) for row in rows]


@router.post("/expert/transcriptions/{revision_id}/training-revocation")
def revoke_revision_training_approval(
    revision_id: int,
    user: dict[str, Any] = Depends(require_roles(*EXPERT_ROLES)),
):
    with _connect() as connection:
        with connection.cursor() as cursor:
            row = cursor.execute(
                """UPDATE expert_training_approvals
                   SET approval_status = 'revoked', revoked_at = NOW()
                   WHERE revision_id = %s AND approval_status = 'active'
                   RETURNING id, revision_id, approval_status, revoked_at""",
                (revision_id,),
            ).fetchone()
            if row is None:
                raise HTTPException(status_code=404, detail="Active training approval not found")
            affected = cursor.execute(
                """SELECT id, export_key FROM htr_dataset_exports
                   WHERE status = 'revoked' AND id IN (
                     SELECT export_id FROM htr_dataset_export_items WHERE revision_id = %s
                   )""",
                (revision_id,),
            ).fetchall()
            purged = sum(_purge_revoked_export(cursor, item["id"], item["export_key"]) for item in affected)
            _audit(cursor, user["id"], "htr.training_approval_revoked", None,
                   {"revision_id": revision_id, "affected_exports": len(affected),
                    "purged_exports": purged})
    return {**dict(row), "affected_exports": len(affected), "purged_exports": purged}


@router.post("/expert/htr/datasets", status_code=201)
def create_htr_dataset_snapshot(
    payload: DatasetExportInput,
    user: dict[str, Any] = Depends(require_roles(*EXPERT_ROLES)),
):
    with _connect() as connection:
        with connection.cursor() as cursor:
            eligible = cursor.execute(
                """SELECT DISTINCT ON (tr.page_line_id)
                          tr.id AS revision_id, tr.revision_number, tr.text_syriac,
                          eligible.approval_id, eligible.approval_event_id,
                          eligible.approval_snapshot_sha256, tr.page_line_id,
                          pl.baseline, pl.polygon, p.id AS page_id, p.image_sha256,
                          m.id AS manuscript_id, p.license_id, tr.transcription_license_id
                   FROM training_eligible_revisions eligible
                   JOIN transcription_revisions tr ON tr.id = eligible.revision_id
                   JOIN page_lines pl ON pl.id = tr.page_line_id
                   JOIN manuscript_pages p ON p.id = pl.page_id
                   JOIN manuscripts m ON m.id = p.manuscript_id
                   WHERE cardinality(m.dialect_codes) > 0
                     AND NOT EXISTS (
                       SELECT 1 FROM unnest(m.dialect_codes) AS dialect(code)
                       WHERE dialect.code IS NULL
                          OR lower(btrim(dialect.code)) NOT IN ('cpa', 'christian-palestinian-aramaic')
                   )
                     AND NOT EXISTS (
                       SELECT 1 FROM transcription_revisions newer
                       WHERE newer.page_line_id = tr.page_line_id
                         AND newer.revision_number > tr.revision_number
                   )
                   AND NOT EXISTS (
                       SELECT 1 FROM transcription_annotations a
                       WHERE a.revision_id = tr.id
                         AND a.reading_status IN ('uncertain', 'restored')
                   )
                   ORDER BY tr.page_line_id, tr.revision_number DESC""",
            ).fetchall()
            if not eligible:
                raise HTTPException(status_code=409, detail="No fully reviewed, explicitly training-authorized lines are currently eligible")
            for item in eligible:
                current_digest = build_approval_snapshot_sha256({
                    "id": item["revision_id"],
                    "revision_number": item["revision_number"],
                    "text_syriac": item["text_syriac"],
                    "page_id": item["page_id"],
                    "image_sha256": item["image_sha256"],
                    "license_id": item["license_id"],
                    "transcription_license_id": item["transcription_license_id"],
                    "baseline": item["baseline"],
                    "polygon": item["polygon"],
                })
                if current_digest != item["approval_snapshot_sha256"]:
                    raise HTTPException(status_code=409, detail="Reviewed source changed after expert approval; a new approval is required")
            try:
                manuscript_splits = _assign_manuscript_splits(
                    [item["manuscript_id"] for item in eligible]
                )
            except ValueError as exc:
                raise HTTPException(status_code=409, detail=str(exc)) from exc
            try:
                export = cursor.execute(
                    """INSERT INTO htr_dataset_exports
                       (dataset_name, dataset_version, created_by, item_count,
                        export_metadata)
                       VALUES (%s, %s, %s, %s, %s::jsonb)
                       RETURNING id, dataset_name, dataset_version, status,
                                 item_count, created_at""",
                    (payload.dataset_name, payload.dataset_version, user["id"],
                     len(eligible),
                     '{"engine":"kraken","format":"PAGE XML","split_strategy":"stable hash-ranked manuscript-level 80/10/10; all three splits populated","unicode_normalization":"preserve source text"}'),
                ).fetchone()
            except Exception as exc:
                # Keep uniqueness conflicts explicit without leaking SQL details.
                if getattr(exc, "sqlstate", None) == "23505":
                    raise HTTPException(status_code=409, detail="Dataset name and version already exist") from exc
                raise
            for item in eligible:
                cursor.execute(
                    """INSERT INTO htr_dataset_export_items
                       (export_id, revision_id, training_approval_id, training_approval_event_id,
                        approval_snapshot_sha256, page_id, license_id,
                        transcription_license_id, image_sha256, split)
                       VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s)""",
                    (export["id"], item["revision_id"], item["approval_id"], item["approval_event_id"],
                     item["approval_snapshot_sha256"], item["page_id"], item["license_id"],
                     item["transcription_license_id"], item["image_sha256"],
                     manuscript_splits[item["manuscript_id"]]),
                )
            _audit(cursor, user["id"], "htr.dataset_snapshot_created", None,
                   {"dataset_export_id": export["id"], "item_count": len(eligible),
                    "dataset_name": payload.dataset_name, "dataset_version": payload.dataset_version})
    return dict(export)


@router.get("/expert/htr/datasets")
def list_htr_dataset_snapshots(
    user: dict[str, Any] = Depends(require_roles(*EXPERT_ROLES)),
):
    with _connect() as connection:
        rows = connection.execute(
            """SELECT id, dataset_name, dataset_version, status, created_by,
                      item_count, manifest_sha256, created_at, exported_at
               FROM htr_dataset_exports
               ORDER BY created_at DESC, id DESC"""
        ).fetchall()
    return [dict(row) for row in rows]


@router.get("/expert/htr/datasets/{export_id}")
def get_htr_dataset_snapshot(
    export_id: int,
    user: dict[str, Any] = Depends(require_roles(*EXPERT_ROLES)),
):
    with _connect() as connection:
        export = connection.execute(
            """SELECT id, dataset_name, dataset_version, status, created_by,
                      item_count, manifest_sha256, export_metadata, created_at, exported_at
               FROM htr_dataset_exports WHERE id = %s""",
            (export_id,),
        ).fetchone()
        if export is None:
            raise HTTPException(status_code=404, detail="HTR dataset snapshot not found")
        counts = connection.execute(
            """SELECT split, COUNT(*) AS item_count
               FROM htr_dataset_export_items WHERE export_id = %s
               GROUP BY split ORDER BY split""",
            (export_id,),
        ).fetchall()
    return {**dict(export), "splits": [dict(row) for row in counts]}


@router.post("/admin/htr/datasets/{export_id}/revoke")
def revoke_htr_dataset_snapshot(
    export_id: int,
    user: dict[str, Any] = Depends(require_roles("admin")),
):
    with _connect() as connection:
        with connection.cursor() as cursor:
            row = cursor.execute(
                """SELECT id, dataset_name, dataset_version, status, export_key
                   FROM htr_dataset_exports WHERE id = %s FOR UPDATE""",
                (export_id,),
            ).fetchone()
            if row is None:
                raise HTTPException(status_code=404, detail="HTR dataset snapshot not found")
            if row["status"] in ("prepared", "exported"):
                cursor.execute(
                    "UPDATE htr_dataset_exports SET status = 'revoked' WHERE id = %s",
                    (export_id,),
                )
                row["status"] = "revoked"
            if row["status"] != "revoked":
                raise HTTPException(status_code=409, detail="HTR dataset snapshot cannot be revoked from its current state")
            purged = _purge_revoked_export(cursor, row["id"], row["export_key"])
            _audit(cursor, user["id"], "htr.dataset_snapshot_revoked", None,
                   {"dataset_export_id": export_id, "purged": purged})
    return {key: row[key] for key in ("id", "dataset_name", "dataset_version", "status")} | {"purged": purged}
