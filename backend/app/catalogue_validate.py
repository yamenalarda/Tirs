"""Validate manuscript-level CPA catalogue JSONL against its versioned JSON Schema."""
from __future__ import annotations

import argparse
import json
import sys
from collections import Counter
from pathlib import Path
from typing import Any

from jsonschema import Draft202012Validator, FormatChecker


DEFAULT_SCHEMA = (
    Path(__file__).resolve().parents[2]
    / "data"
    / "catalogue"
    / "manuscript-record.schema.json"
)


class CatalogueValidationError(ValueError):
    """Raised when catalogue records or cross-record references are inconsistent."""


def _read_jsonl(path: Path) -> list[dict[str, Any]]:
    records: list[dict[str, Any]] = []
    with path.open("r", encoding="utf-8-sig") as stream:
        for line_number, raw in enumerate(stream, start=1):
            if not raw.strip():
                continue
            try:
                value = json.loads(raw)
            except json.JSONDecodeError as exc:
                raise CatalogueValidationError(
                    f"line {line_number}: invalid JSON: {exc.msg}"
                ) from exc
            if not isinstance(value, dict):
                raise CatalogueValidationError(
                    f"line {line_number}: each JSONL row must be an object"
                )
            records.append(value)
    if not records:
        raise CatalogueValidationError("catalogue contains no manuscript records")
    return records


def validate_catalogue(
    manifest_path: Path,
    schema_path: Path = DEFAULT_SCHEMA,
) -> dict[str, Any]:
    schema = json.loads(schema_path.read_text(encoding="utf-8"))
    Draft202012Validator.check_schema(schema)
    validator = Draft202012Validator(schema, format_checker=FormatChecker())
    records = _read_jsonl(manifest_path)

    issues: list[str] = []
    for line_number, record in enumerate(records, start=1):
        for error in sorted(validator.iter_errors(record), key=lambda item: list(map(str, item.path))):
            location = "/".join(str(part) for part in error.absolute_path) or "$"
            issues.append(f"line {line_number} {location}: {error.message}")

    if issues:
        raise CatalogueValidationError("\n".join(issues))

    manuscript_ids: set[str] = set()
    page_ids: set[str] = set()
    image_ids: set[str] = set()
    text_ids: set[str] = set()
    page_sequences: dict[str, set[int]] = {}
    image_source_refs: list[tuple[str, str]] = []
    text_source_refs: list[tuple[str, str]] = []
    counts: Counter[str] = Counter()
    page_labels: Counter[str] = Counter()

    for record in records:
        manuscript_id = record["manuscript_id"]
        if manuscript_id in manuscript_ids:
            issues.append(f"duplicate manuscript_id: {manuscript_id}")
        manuscript_ids.add(manuscript_id)
        counts["manuscripts"] += 1

        for page in record["pages"]:
            page_id = page["page_id"]
            if page_id in page_ids:
                issues.append(f"duplicate page_id: {page_id}")
            page_ids.add(page_id)
            sequence = page["sequence"]
            sequences = page_sequences.setdefault(manuscript_id, set())
            if sequence in sequences:
                issues.append(
                    f"duplicate page sequence {sequence} in manuscript {manuscript_id}"
                )
            sequences.add(sequence)
            counts["pages"] += 1
            page_labels[page["page_label"]] += 1

            for image_record in page["images"]:
                image_id = image_record["image_id"]
                if image_id in image_ids:
                    issues.append(f"duplicate image_id: {image_id}")
                image_ids.add(image_id)
                counts["images"] += 1
                source_image_id = image_record.get("source_image_id")
                if source_image_id:
                    image_source_refs.append((image_id, source_image_id))

            for text_record in page["texts"]:
                text_id = text_record["text_id"]
                if text_id in text_ids:
                    issues.append(f"duplicate text_id: {text_id}")
                text_ids.add(text_id)
                counts["text_units"] += 1
                based_on = text_record.get("based_on_text_id")
                if based_on:
                    text_source_refs.append((text_id, based_on))

                status = text_record["status"]
                content = text_record.get("content")
                review = text_record.get("review")
                if status == "not_started" and content is not None:
                    issues.append(f"{text_id}: not_started text must have null content")
                if status in {"draft", "needs_review", "reviewed"} and not (
                    isinstance(content, str) and content.strip()
                ):
                    issues.append(f"{text_id}: {status} text must contain non-empty content")
                if status == "reviewed" and not (
                    isinstance(review, dict) and review.get("status") == "approved"
                    and review.get("reviewer_id") and review.get("reviewed_at")
                ):
                    issues.append(
                        f"{text_id}: reviewed text requires an approved review, reviewer, and timestamp"
                    )
                if isinstance(review, dict) and review.get("status") == "approved" and status != "reviewed":
                    issues.append(f"{text_id}: approved review requires status=reviewed")

    for image_id, source_id in image_source_refs:
        if source_id not in image_ids:
            issues.append(f"{image_id}: source_image_id does not exist: {source_id}")
    for text_id, source_id in text_source_refs:
        if source_id not in text_ids:
            issues.append(f"{text_id}: based_on_text_id does not exist: {source_id}")

    if issues:
        raise CatalogueValidationError("\n".join(issues))

    return {
        "status": "valid",
        "manuscript_count": counts["manuscripts"],
        "page_count": counts["pages"],
        "image_count": counts["images"],
        "text_unit_count": counts["text_units"],
        "pages_without_images": sum(
            1 for record in records for page in record["pages"] if not page["images"]
        ),
        "text_units_not_started": sum(
            1 for record in records for page in record["pages"]
            for text_record in page["texts"] if text_record["status"] == "not_started"
        ),
        "dialect_counts": dict(sorted(Counter(
            record["research_scope"]["target_dialect_code"] for record in records
        ).items())),
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    subparsers = parser.add_subparsers(dest="command", required=True)
    validate_parser = subparsers.add_parser("validate", help="validate a manuscript catalogue JSONL file")
    validate_parser.add_argument("--manifest", type=Path, required=True)
    validate_parser.add_argument("--schema", type=Path, default=DEFAULT_SCHEMA)
    args = parser.parse_args()

    try:
        result = validate_catalogue(args.manifest, args.schema)
    except (OSError, json.JSONDecodeError, CatalogueValidationError) as exc:
        print(f"Catalogue validation failed: {exc}", file=sys.stderr)
        return 2
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
