"""Export immutable, rights-checked HTR snapshots as Kraken-compatible PAGE XML.

Install the optional HTR environment first:
    pip install -r requirements-htr.txt

Then run:
    python -m app.htr_dataset export <export_id> --output /secure/path/dataset

The output directory contains licensed training copies. Store it privately and
never publish it unless redistribution rights are independently verified.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import shutil
import sys
import uuid
import xml.etree.ElementTree as ET
from collections import defaultdict
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import psycopg
from PIL import Image
from psycopg.rows import dict_row

from app.storage import get_storage_backend
from app.htr_storage import export_root, purge_export, resolve_export_key
from app.htr_provenance import approval_snapshot_sha256

PAGE_NS = "http://schema.primaresearch.org/PAGE/gts/pagecontent/2019-07-15"
ET.register_namespace("", PAGE_NS)


def _tag(name: str) -> str:
    return f"{{{PAGE_NS}}}{name}"


def _db_connect():
    url = os.environ.get("DIRECT_DATABASE_URL") or os.environ.get("DATABASE_URL")
    if not url:
        raise RuntimeError("DIRECT_DATABASE_URL or DATABASE_URL is not set")
    return psycopg.connect(
        url.replace("postgresql+psycopg://", "postgresql://", 1),
        row_factory=dict_row,
        connect_timeout=10,
        prepare_threshold=None,
    )


def _points(value: Any) -> str:
    points = value if isinstance(value, list) else json.loads(value)
    if len(points) < 2:
        raise ValueError("Line geometry must contain at least two points")
    normalized = []
    for point in points:
        if not isinstance(point, (list, tuple)) or len(point) != 2:
            raise ValueError("Invalid line geometry point")
        x, y = int(round(float(point[0]))), int(round(float(point[1])))
        if x < 0 or y < 0:
            raise ValueError("Negative image coordinates are not allowed")
        normalized.append(f"{x},{y}")
    return " ".join(normalized)


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _page_xml(page: dict[str, Any], image_name: str, width: int, height: int) -> bytes:
    root = ET.Element(_tag("PcGts"), {"xmlns:xsi": "http://www.w3.org/2001/XMLSchema-instance"})
    metadata = ET.SubElement(root, _tag("Metadata"))
    ET.SubElement(metadata, _tag("Creator")).text = "Tirs HTR dataset exporter"
    ET.SubElement(metadata, _tag("Created")).text = datetime.now(timezone.utc).isoformat()
    ET.SubElement(metadata, _tag("LastChange")).text = datetime.now(timezone.utc).isoformat()
    page_el = ET.SubElement(
        root, _tag("Page"),
        {"imageFilename": image_name, "imageWidth": str(width), "imageHeight": str(height),
         "readingDirection": "right-to-left"},
    )
    for index, line in enumerate(page["lines"], start=1):
        coords = _points(line["polygon"])
        baseline = _points(line["baseline"])
        region = ET.SubElement(page_el, _tag("TextRegion"), {"id": f"region_{index}"})
        ET.SubElement(region, _tag("Coords"), {"points": coords})
        line_el = ET.SubElement(region, _tag("TextLine"), {"id": f"line_{line['line_number']}"})
        ET.SubElement(line_el, _tag("Coords"), {"points": coords})
        ET.SubElement(line_el, _tag("Baseline"), {"points": baseline})
        text_equiv = ET.SubElement(line_el, _tag("TextEquiv"), {"index": "0"})
        ET.SubElement(text_equiv, _tag("Unicode")).text = line["text_syriac"]
    return ET.tostring(root, encoding="utf-8", xml_declaration=True)


def _export_dataset_internal(export_id: int, output_dir: Path) -> dict[str, Any]:
    if output_dir.exists() and any(output_dir.iterdir()):
        raise FileExistsError("Output directory must be new or empty")
    output_dir.mkdir(parents=True, exist_ok=True)

    with _db_connect() as connection:
        export = connection.execute(
            """SELECT id, dataset_name, dataset_version, status, item_count
               FROM htr_dataset_exports WHERE id = %s""",
            (export_id,),
        ).fetchone()
        if export is None:
            raise ValueError("Dataset snapshot not found")
        if export["status"] != "prepared":
            raise ValueError("Only prepared dataset snapshots can be exported")
        rows = connection.execute(
            """SELECT i.id AS item_id, i.split, i.training_approval_id,
                      i.training_approval_event_id, i.approval_snapshot_sha256,
                      i.image_sha256 AS snapshot_sha256, tr.id AS revision_id, tr.text_syriac, tr.revision_number,
                      pl.id AS line_id, pl.line_number, pl.baseline, pl.polygon,
                      p.id AS page_id, p.page_label, p.image_object_key,
                      p.image_sha256, p.media_type, m.id AS manuscript_id,
                      m.shelfmark, l.id AS license_id, tl.id AS transcription_license_id
               FROM htr_dataset_export_items i
               JOIN training_eligible_revisions eligible
                 ON eligible.revision_id = i.revision_id
                AND eligible.approval_id = i.training_approval_id
                AND eligible.approval_event_id = i.training_approval_event_id
                AND eligible.approval_snapshot_sha256 = i.approval_snapshot_sha256
                AND eligible.transcription_license_id = i.transcription_license_id
               JOIN transcription_revisions tr ON tr.id = i.revision_id
               JOIN page_lines pl ON pl.id = tr.page_line_id
               JOIN manuscript_pages p ON p.id = i.page_id AND p.id = pl.page_id
               JOIN manuscripts m ON m.id = p.manuscript_id
               JOIN licenses l ON l.id = p.license_id
               JOIN licenses tl ON tl.id = i.transcription_license_id
               WHERE i.export_id = %s AND i.license_id = l.id
                 AND i.image_sha256 = p.image_sha256
                 AND cardinality(m.dialect_codes) > 0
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
               ORDER BY i.split, m.id, p.id, pl.line_number""",
            (export_id,),
        ).fetchall()
        if len(rows) != export["item_count"] or not rows:
            raise PermissionError("Dataset eligibility changed after snapshot creation; export is blocked")
        for row in rows:
            digest = approval_snapshot_sha256({
                "id": row["revision_id"],
                "revision_number": row["revision_number"],
                "text_syriac": row["text_syriac"],
                "page_id": row["page_id"],
                "image_sha256": row["image_sha256"],
                "license_id": row["license_id"],
                "transcription_license_id": row["transcription_license_id"],
                "baseline": row["baseline"],
                "polygon": row["polygon"],
            })
            if digest != row["approval_snapshot_sha256"]:
                raise PermissionError("Approved source changed after snapshot creation; export is blocked")

        grouped: dict[tuple[str, int], dict[str, Any]] = {}
        for row in rows:
            key = (row["split"], row["page_id"])
            if key not in grouped:
                grouped[key] = {
                    "split": row["split"], "page_id": row["page_id"],
                    "manuscript_id": row["manuscript_id"], "shelfmark": row["shelfmark"],
                    "page_label": row["page_label"], "image_object_key": row["image_object_key"],
                    "image_sha256": row["image_sha256"], "media_type": row["media_type"],
                    "lines": [],
                }
            grouped[key]["lines"].append({
                "line_number": row["line_number"], "baseline": row["baseline"],
                "polygon": row["polygon"], "text_syriac": row["text_syriac"],
                "revision_id": row["revision_id"],
                "training_approval_id": row["training_approval_id"],
                "training_approval_event_id": row["training_approval_event_id"],
                "approval_snapshot_sha256": row["approval_snapshot_sha256"],
                "license_id": row["license_id"],
                "transcription_license_id": row["transcription_license_id"],
            })

    storage = get_storage_backend()
    splits: dict[str, list[str]] = {"train": [], "validation": [], "test": []}
    manifest_items = []
    for (split, page_id), page in grouped.items():
        source = storage.resolve(page["image_object_key"])
        if _sha256(source) != page["image_sha256"]:
            raise ValueError(f"Stored image integrity check failed for page {page_id}")
        with Image.open(source) as opened:
            width, height = opened.size
        for line in page["lines"]:
            for key in ("baseline", "polygon"):
                for x, y in (line[key] if isinstance(line[key], list) else json.loads(line[key])):
                    if float(x) > width or float(y) > height:
                        raise ValueError(f"Line geometry exceeds source image bounds on page {page_id}")
        split_dir = output_dir / split
        split_dir.mkdir(parents=True, exist_ok=True)
        suffix = source.suffix.lower() or ".png"
        image_name = f"page_{page_id}{suffix}"
        xml_name = f"page_{page_id}.xml"
        shutil.copyfile(source, split_dir / image_name)
        xml_bytes = _page_xml(page, image_name, width, height)
        (split_dir / xml_name).write_bytes(xml_bytes)
        rel_xml = f"{split}/{xml_name}"
        splits[split].append(rel_xml)
        manifest_items.append({
            "page_id": page_id, "manuscript_id": page["manuscript_id"],
            "shelfmark": page["shelfmark"], "page_label": page["page_label"],
            "split": split, "line_count": len(page["lines"]),
            "revision_ids": [line["revision_id"] for line in page["lines"]],
            "training_approval_ids": [line["training_approval_id"] for line in page["lines"]],
            "training_approval_event_ids": [line["training_approval_event_id"] for line in page["lines"]],
            "approval_snapshot_sha256": [line["approval_snapshot_sha256"] for line in page["lines"]],
            "license_ids": [line["license_id"] for line in page["lines"]],
            "transcription_license_ids": [line["transcription_license_id"] for line in page["lines"]],
            "image_sha256": page["image_sha256"], "page_xml": rel_xml,
            "page_xml_sha256": hashlib.sha256(xml_bytes).hexdigest(),
        })

    manifest = {
        "dataset": export["dataset_name"], "version": export["dataset_version"],
        "export_id": export_id, "format": "PAGE XML 2019-07-15",
        "engine": "Kraken 7.3.0", "text_direction": "right-to-left",
        "unicode_normalization": "preserved exactly as reviewed; no normalization applied",
        "split_strategy": "stable manuscript-level assignment; no manuscript crosses splits",
        "item_count": len(rows), "page_count": len(grouped),
        "splits": splits, "items": manifest_items,
        "created_at": datetime.now(timezone.utc).isoformat(),
    }
    manifest_bytes = json.dumps(manifest, ensure_ascii=False, sort_keys=True, indent=2).encode("utf-8")
    (output_dir / "manifest.json").write_bytes(manifest_bytes)
    manifest_hash = hashlib.sha256(manifest_bytes).hexdigest()
    (output_dir / "manifest.sha256").write_text(manifest_hash + "  manifest.json\n", encoding="utf-8")
    (output_dir / "DATA_RIGHTS.txt").write_text(
        "PRIVATE HTR TRAINING DATASET\n"
        "This export contains manuscript images and transcriptions approved for training only.\n"
        "Do not redistribute, publish, or reuse for another purpose without separate verified rights.\n"
        "Each page remains subject to its source license and approval record in Tirs.\n",
        encoding="utf-8",
    )

    with _db_connect() as connection:
        with connection.cursor() as cursor:
            final_rows = cursor.execute(
                """SELECT i.approval_snapshot_sha256, tr.id AS revision_id,
                          tr.revision_number, tr.text_syriac, p.id AS page_id,
                          p.image_sha256, p.license_id, tr.transcription_license_id,
                          pl.baseline, pl.polygon
                   FROM htr_dataset_export_items i
                   JOIN training_eligible_revisions e
                     ON e.revision_id = i.revision_id
                    AND e.approval_id = i.training_approval_id
                    AND e.approval_event_id = i.training_approval_event_id
                    AND e.approval_snapshot_sha256 = i.approval_snapshot_sha256
                    AND e.transcription_license_id = i.transcription_license_id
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
                (export_id,),
            ).fetchall()
            if len(final_rows) != len(rows):
                raise PermissionError("Training rights changed during export; dataset status was not advanced")
            for row in final_rows:
                digest = approval_snapshot_sha256({
                    "id": row["revision_id"],
                    "revision_number": row["revision_number"],
                    "text_syriac": row["text_syriac"],
                    "page_id": row["page_id"],
                    "image_sha256": row["image_sha256"],
                    "license_id": row["license_id"],
                    "transcription_license_id": row["transcription_license_id"],
                    "baseline": row["baseline"],
                    "polygon": row["polygon"],
                })
                if digest != row["approval_snapshot_sha256"]:
                    raise PermissionError("Approved source changed during export; dataset status was not advanced")
            updated = cursor.execute(
                """UPDATE htr_dataset_exports
                   SET status = 'exported', manifest_sha256 = %s,
                       exported_at = NOW(),
                       export_metadata = export_metadata || %s::jsonb
                   WHERE id = %s AND status = 'prepared'
                   RETURNING id""",
                (manifest_hash, json.dumps({"page_count": len(grouped), "split_counts": {k: len(v) for k, v in splits.items()}}), export_id),
            ).fetchone()
            if updated is None:
                raise PermissionError("Dataset was revoked before export could be finalized")
    return {"export_id": export_id, "manifest_sha256": manifest_hash,
            "line_count": len(rows), "page_count": len(grouped),
            "split_counts": {key: len(value) for key, value in splits.items()}}



def export_dataset(export_id: int, output_dir: Path | None = None) -> dict[str, Any]:
    """Build in a private staging directory and publish only after rights checks pass."""
    root = export_root()
    output_dir = (output_dir or (root / f"dataset-{export_id}")).expanduser().resolve()
    try:
        export_key = output_dir.relative_to(root).as_posix()
        resolve_export_key(export_key)
    except ValueError as exc:
        raise ValueError("HTR output must be inside TIRS_HTR_EXPORT_ROOT") from exc
    if output_dir.exists() and any(output_dir.iterdir()):
        raise FileExistsError("Output directory must be new or empty")
    output_dir.parent.mkdir(parents=True, exist_ok=True)
    staging = output_dir.parent / f".{output_dir.name}.staging-{uuid.uuid4().hex}"
    try:
        result = _export_dataset_internal(export_id, staging)
        if output_dir.exists():
            output_dir.rmdir()
        staging.replace(output_dir)
        with _db_connect() as connection:
            updated = connection.execute(
                """UPDATE htr_dataset_exports SET export_key = %s
                   WHERE id = %s AND status = 'exported'""",
                (export_key, export_id),
            )
            if updated.rowcount != 1:
                raise RuntimeError("Dataset snapshot changed before export path registration")
        return result
    except Exception:
        shutil.rmtree(staging, ignore_errors=True)
        shutil.rmtree(output_dir, ignore_errors=True)
        # If the final directory handoff fails, restore a retryable snapshot.
        try:
            with _db_connect() as connection:
                connection.execute(
                    """UPDATE htr_dataset_exports
                       SET status = 'prepared', manifest_sha256 = NULL, exported_at = NULL, export_key = NULL
                       WHERE id = %s AND status = 'exported'""",
                    (export_id,),
                )
        except Exception:
            pass
        raise


def purge_revoked_exports() -> dict[str, int]:
    with _db_connect() as connection:
        rows = connection.execute(
            """SELECT id, export_key FROM htr_dataset_exports
               WHERE status = 'revoked' AND export_key IS NOT NULL
               ORDER BY id"""
        ).fetchall()
    purged = 0
    for row in rows:
        purge_export(row["export_key"])
        with _db_connect() as connection:
            connection.execute(
                """UPDATE htr_dataset_exports SET export_key = NULL, purged_at = NOW()
                   WHERE id = %s AND status = 'revoked' AND export_key = %s""",
                (row["id"], row["export_key"]),
            )
        purged += 1
    return {"purged_exports": purged}


def main() -> int:
    parser = argparse.ArgumentParser(description="Manage private Tirs HTR dataset exports.")
    sub = parser.add_subparsers(dest="command", required=True)
    export = sub.add_parser("export")
    export.add_argument("export_id", type=int)
    export.add_argument("--output", type=Path)
    sub.add_parser("purge-revoked")
    args = parser.parse_args()
    try:
        if args.command == "purge-revoked":
            result = purge_revoked_exports()
        else:
            result = export_dataset(args.export_id, args.output)
    except Exception as exc:
        print(f"HTR dataset operation failed: {exc}", file=sys.stderr)
        return 1
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
