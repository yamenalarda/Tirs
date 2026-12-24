"""Validate and prepare a versioned Tirs corpus package without training a model.

Input is JSONL metadata plus image files rooted in a caller-provided directory.
The original Syriac transcription character sequence is preserved; an NFC derivative is added for downstream comparison and analysis.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import math
import shutil
import sys
import tempfile
import unicodedata
from collections import Counter
from pathlib import Path
from typing import Any

IMAGE_SIGNATURES = (
    (lambda data: data.startswith(b"\xff\xd8\xff"), "jpeg"),
    (lambda data: data.startswith(b"\x89PNG\r\n\x1a\n"), "png"),
    (lambda data: data.startswith((b"II*\x00", b"MM\x00*")), "tiff"),
    (lambda data: len(data) >= 12 and data[:4] == b"RIFF" and data[8:12] == b"WEBP", "webp"),
)
REQUIRED_FIELDS = {
    "record_id", "source_id", "manuscript_id", "page_id", "line_id",
    "line_number", "image_path", "image_sha256", "text_syriac",
    "baseline", "polygon", "dialect_code",
}
OPTIONAL_FIELDS = {
    "page_label", "language_code", "script_code",
    "date_label", "source_reference", "transliteration", "translation",
    "annotation_notes",
}


TARGET_DIALECT_CODES = {"cpa", "christian-palestinian-aramaic"}


class CorpusValidationError(ValueError):
    """Raised when a corpus record or package is inconsistent."""


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _inside_root(root: Path, relative: str) -> Path:
    candidate = (root / relative).resolve()
    try:
        candidate.relative_to(root.resolve())
    except ValueError as exc:
        raise CorpusValidationError("image_path escapes the asset root") from exc
    if not candidate.is_file():
        raise CorpusValidationError(f"image file does not exist: {relative}")
    return candidate


def _validate_geometry(value: Any, minimum: int, field: str) -> list[list[float]]:
    if not isinstance(value, list) or len(value) < minimum:
        raise CorpusValidationError(f"{field} must contain at least {minimum} points")
    points: list[list[float]] = []
    for point in value:
        if not isinstance(point, (list, tuple)) or len(point) != 2:
            raise CorpusValidationError(f"{field} points must be [x, y] pairs")
        x, y = point
        if isinstance(x, bool) or isinstance(y, bool):
            raise CorpusValidationError(f"{field} coordinates must be numeric")
        try:
            x_num, y_num = float(x), float(y)
        except (TypeError, ValueError) as exc:
            raise CorpusValidationError(f"{field} coordinates must be numeric") from exc
        if not math.isfinite(x_num) or not math.isfinite(y_num) or x_num < 0 or y_num < 0:
            raise CorpusValidationError(f"{field} coordinates must be finite and non-negative")
        points.append([x_num, y_num])
    return points


def _validate_syrian_text(value: Any) -> str:
    if not isinstance(value, str) or not value.strip():
        raise CorpusValidationError("text_syriac must be a non-empty string")
    if any(0xD800 <= ord(char) <= 0xDFFF for char in value):
        raise CorpusValidationError("text_syriac contains an invalid Unicode surrogate")
    if not any(0x0700 <= ord(char) <= 0x074F for char in value):
        raise CorpusValidationError("text_syriac must contain at least one Syriac Unicode character")
    return value


def load_records(manifest_path: Path) -> list[dict[str, Any]]:
    records: list[dict[str, Any]] = []
    seen_records: set[str] = set()
    seen_lines: set[str] = set()
    page_images: dict[tuple[str, str], tuple[str, str]] = {}
    seen_page_lines: set[tuple[str, int]] = set()
    with manifest_path.open("r", encoding="utf-8-sig") as stream:
        for line_number, raw in enumerate(stream, start=1):
            if not raw.strip():
                continue
            try:
                record = json.loads(raw)
            except json.JSONDecodeError as exc:
                raise CorpusValidationError(f"line {line_number}: invalid JSON: {exc.msg}") from exc
            if not isinstance(record, dict):
                raise CorpusValidationError(f"line {line_number}: each JSONL row must be an object")
            missing = REQUIRED_FIELDS - record.keys()
            unknown = record.keys() - REQUIRED_FIELDS - OPTIONAL_FIELDS
            if missing:
                raise CorpusValidationError(f"line {line_number}: missing fields: {', '.join(sorted(missing))}")
            if unknown:
                raise CorpusValidationError(f"line {line_number}: unknown fields: {', '.join(sorted(unknown))}")
            for key in ("record_id", "source_id", "manuscript_id", "page_id", "line_id", "image_path"):
                if not isinstance(record[key], str) or not record[key].strip():
                    raise CorpusValidationError(f"line {line_number}: {key} must be a non-empty string")
            if record["record_id"] in seen_records:
                raise CorpusValidationError(f"line {line_number}: duplicate record_id {record['record_id']}")
            if record["line_id"] in seen_lines:
                raise CorpusValidationError(f"line {line_number}: duplicate line_id {record['line_id']}")
            seen_records.add(record["record_id"])
            seen_lines.add(record["line_id"])
            if isinstance(record["line_number"], bool) or not isinstance(record["line_number"], int) or record["line_number"] < 1:
                raise CorpusValidationError(f"line {line_number}: line_number must be a positive integer")
            digest = record["image_sha256"]
            if not isinstance(digest, str) or len(digest) != 64 or any(c not in "0123456789abcdef" for c in digest.lower()):
                raise CorpusValidationError(f"line {line_number}: image_sha256 must be a SHA-256 hex digest")
            record["text_syriac"] = _validate_syrian_text(record["text_syriac"])
            record["baseline"] = _validate_geometry(record["baseline"], 2, "baseline")
            record["polygon"] = _validate_geometry(record["polygon"], 3, "polygon")
            if record.get("language_code") and not isinstance(record["language_code"], str):
                raise CorpusValidationError(f"line {line_number}: language_code must be a string")
            if record.get("script_code") and not isinstance(record["script_code"], str):
                raise CorpusValidationError(f"line {line_number}: script_code must be a string")
            dialect_code = record["dialect_code"]
            if (not isinstance(dialect_code, str)
                    or dialect_code.strip().lower() not in TARGET_DIALECT_CODES):
                raise CorpusValidationError(
                    f"line {line_number}: dialect_code must explicitly identify Christian Palestinian Aramaic (cpa)"
                )
            page_key = (record["manuscript_id"], record["page_id"])
            page_line_key = (record["page_id"], record["line_number"])
            if page_line_key in seen_page_lines:
                raise CorpusValidationError(f"line {line_number}: duplicate line_number on page")
            seen_page_lines.add(page_line_key)
            identity = (record["image_path"], digest.lower())
            if page_key in page_images and page_images[page_key] != identity:
                raise CorpusValidationError(f"line {line_number}: page_id maps to inconsistent image metadata")
            page_images[page_key] = identity
            records.append(record)
    if not records:
        raise CorpusValidationError("corpus manifest contains no records")
    return records


def validate_records(records: list[dict[str, Any]], asset_root: Path) -> dict[str, Any]:
    images: dict[str, Path] = {}
    image_hashes: dict[str, str] = {}
    for record in records:
        path = _inside_root(asset_root, record["image_path"])
        actual_hash = sha256_file(path)
        expected_hash = record["image_sha256"].lower()
        if actual_hash != expected_hash:
            raise CorpusValidationError(f"image checksum mismatch for {record['image_path']}")
        if path not in images.values():
            with path.open("rb") as stream:
                header = stream.read(16)
            if not any(check(header) for check, _kind in IMAGE_SIGNATURES):
                raise CorpusValidationError(f"unsupported or invalid image signature: {record['image_path']}")
        images[record["image_path"]] = path
        image_hashes[record["image_path"]] = actual_hash
    manuscripts = {record["manuscript_id"] for record in records}
    pages = {record["page_id"] for record in records}
    return {
        "record_count": len(records),
        "manuscript_count": len(manuscripts),
        "page_count": len(pages),
        "unique_image_count": len(set(image_hashes.values())),
        "source_counts": dict(sorted(Counter(r["source_id"] for r in records).items())),
        "dialect_counts": dict(sorted(Counter(r.get("dialect_code") or "unspecified" for r in records).items())),
        "script_counts": dict(sorted(Counter(r.get("script_code") or "unspecified" for r in records).items())),
    }


def manuscript_splits(manuscript_ids: set[str], seed: str = "tirs-m6-v1") -> dict[str, str]:
    """Assign whole manuscripts deterministically; small corpora remain explicitly unassigned."""
    ordered = sorted(manuscript_ids, key=lambda value: hashlib.sha256(f"{seed}:{value}".encode("utf-8")).hexdigest())
    if len(ordered) < 3:
        return {manuscript_id: "unassigned" for manuscript_id in ordered}
    count = len(ordered)
    train_count = max(1, int(count * 0.8))
    validation_count = max(1, int(count * 0.1))
    test_count = count - train_count - validation_count
    if test_count < 1:
        train_count -= 1
        test_count = 1
    labels = (["train"] * train_count + ["validation"] * validation_count + ["test"] * test_count)
    return dict(zip(ordered, labels, strict=True))


def prepare_corpus(manifest_path: Path, asset_root: Path, output_dir: Path, seed: str = "tirs-m6-v1") -> dict[str, Any]:
    records = load_records(manifest_path)
    summary = validate_records(records, asset_root)
    splits = manuscript_splits({record["manuscript_id"] for record in records}, seed)
    output_dir = output_dir.expanduser().resolve()
    if output_dir.exists() and not output_dir.is_dir():
        raise FileExistsError("output path exists and is not a directory")
    if output_dir.exists() and any(output_dir.iterdir()):
        raise FileExistsError("output directory must be new or empty")
    output_dir.parent.mkdir(parents=True, exist_ok=True)
    staging = Path(tempfile.mkdtemp(prefix=f".{output_dir.name}.staging-", dir=output_dir.parent))
    try:
        image_targets: dict[str, str] = {}
        output_records = []
        split_counts: Counter[str] = Counter()
        for record in records:
            image_hash = record["image_sha256"].lower()
            if image_hash not in image_targets:
                source = _inside_root(asset_root, record["image_path"])
                suffix = source.suffix.lower()
                if suffix not in {".jpg", ".jpeg", ".png", ".tif", ".tiff", ".webp"}:
                    suffix = ".img"
                target_rel = f"images/{image_hash}{suffix}"
                target = staging / target_rel
                target.parent.mkdir(parents=True, exist_ok=True)
                shutil.copyfile(source, target)
                image_targets[image_hash] = target_rel
            prepared = dict(record)
            prepared["image_path"] = image_targets[image_hash]
            prepared["text_syriac_original"] = record["text_syriac"]
            prepared["text_syriac_nfc"] = unicodedata.normalize("NFC", record["text_syriac"])
            prepared["split"] = splits[record["manuscript_id"]]
            output_records.append(prepared)
            split_counts[prepared["split"]] += 1
        records_path = staging / "records.jsonl"
        with records_path.open("w", encoding="utf-8", newline="\n") as stream:
            for record in output_records:
                stream.write(json.dumps(record, ensure_ascii=False, sort_keys=True) + "\n")
        summary.update({
            "seed": seed,
            "split_strategy": "deterministic manuscript-level SHA-256 assignment",
            "split_counts": dict(sorted(split_counts.items())),
            "unassigned_manuscript_count": sum(1 for value in splits.values() if value == "unassigned"),
            "text_policy": "original Syriac text preserved; NFC derivative stored separately",
            "record_file": "records.jsonl",
            "image_files": len(image_targets),
        })
        manifest_bytes = (json.dumps(summary, ensure_ascii=False, sort_keys=True, indent=2) + "\n").encode("utf-8")
        (staging / "dataset-manifest.json").write_bytes(manifest_bytes)
        (staging / "dataset-manifest.sha256").write_text(hashlib.sha256(manifest_bytes).hexdigest() + "  dataset-manifest.json\n", encoding="ascii")
        (staging / "README.txt").write_text(
            "Tirs prepared corpus package\n"
            "This package contains curated records and source images.\n"
            "No model training or inference was run during preparation.\n"
            "Manuscripts are assigned as whole units; small corpora may contain unassigned records.\n"
            "The original Syriac transcription is retained alongside a separate NFC derivative.\n",
            encoding="utf-8",
        )
        if output_dir.exists():
            output_dir.rmdir()
        staging.replace(output_dir)
        return summary
    except Exception:
        shutil.rmtree(staging, ignore_errors=True)
        raise


def main() -> int:
    parser = argparse.ArgumentParser(description="Validate and prepare Tirs corpus data; does not train models.")
    sub = parser.add_subparsers(dest="command", required=True)
    for name in ("validate", "prepare"):
        command = sub.add_parser(name)
        command.add_argument("--manifest", type=Path, required=True)
        command.add_argument("--assets", type=Path, required=True)
        if name == "prepare":
            command.add_argument("--output", type=Path, required=True)
            command.add_argument("--seed", default="tirs-m6-v1")
    args = parser.parse_args()
    try:
        records = load_records(args.manifest)
        summary = validate_records(records, args.assets)
        if args.command == "prepare":
            summary = prepare_corpus(args.manifest, args.assets, args.output, args.seed)
        print(json.dumps(summary, ensure_ascii=False, indent=2))
    except Exception as exc:
        print(f"Corpus operation failed: {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
