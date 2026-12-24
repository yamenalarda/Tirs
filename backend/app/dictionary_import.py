"""Rights-aware CSV intake for the CPA dictionary."""
from __future__ import annotations

import csv
import hashlib
import io
import unicodedata
from collections import OrderedDict
from typing import Any

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile

from app.auth import _audit, _connect, require_roles

router = APIRouter(prefix="/api/v1/admin/dictionary/imports", tags=["dictionary imports"])

MAX_UPLOAD_BYTES = 5 * 1024 * 1024
MAX_ROWS = 5000
REQUIRED_COLUMNS = {
    "lemma", "language_code", "dialect_code", "gloss", "gloss_language",
}
OPTIONAL_COLUMNS = {
    "normalized_lemma", "entry_grammatical_note", "sense_number",
    "definition", "sense_grammatical_note", "evidence_note",
}
TEMPLATE_COLUMNS = [
    "lemma", "normalized_lemma", "language_code", "dialect_code",
    "entry_grammatical_note", "sense_number", "gloss", "gloss_language",
    "definition", "sense_grammatical_note", "evidence_note",
]


def parse_dictionary_csv(raw: bytes) -> tuple[list[dict[str, Any]], int]:
    """Parse and validate a UTF-8 CSV; one row represents one lexical sense."""
    if not raw:
        raise ValueError("The CSV file is empty")
    if len(raw) > MAX_UPLOAD_BYTES:
        raise ValueError("CSV file exceeds the 5 MiB upload limit")
    try:
        decoded = raw.decode("utf-8-sig", errors="strict")
    except UnicodeDecodeError as exc:
        raise ValueError("CSV must be UTF-8 encoded") from exc

    reader = csv.DictReader(io.StringIO(decoded, newline=""), strict=True)
    headers = reader.fieldnames
    if not headers:
        raise ValueError("CSV header row is missing")
    if len(headers) != len(set(headers)):
        raise ValueError("CSV contains duplicate column names")
    missing = REQUIRED_COLUMNS - set(headers)
    unknown = set(headers) - REQUIRED_COLUMNS - OPTIONAL_COLUMNS
    if missing:
        raise ValueError(f"Missing required columns: {', '.join(sorted(missing))}")
    if unknown:
        raise ValueError(f"Unknown columns: {', '.join(sorted(unknown))}")

    grouped: OrderedDict[tuple[str, str, str, str, str], dict[str, Any]] = OrderedDict()
    row_count = 0
    try:
        for row_number, row in enumerate(reader, start=2):
            if row is None or not any((value or "").strip() for value in row.values()):
                continue
            row_count += 1
            if row_count > MAX_ROWS:
                raise ValueError(f"CSV exceeds the {MAX_ROWS} data-row limit")
            if None in row:
                raise ValueError(f"Row {row_number}: too many CSV fields")
            values = {key: (value or "").strip() for key, value in row.items()}
            missing_values = [key for key in REQUIRED_COLUMNS if not values.get(key)]
            if missing_values:
                raise ValueError(f"Row {row_number}: missing values for {', '.join(sorted(missing_values))}")

            lemma = unicodedata.normalize("NFC", values["lemma"])
            if not any("\u0700" <= char <= "\u074f" or "\u0860" <= char <= "\u086f" for char in lemma):
                raise ValueError(f"Row {row_number}: lemma must contain Syriac Unicode")
            dialect = values["dialect_code"].upper()
            if dialect != "CPA":
                raise ValueError(f"Row {row_number}: only explicitly scoped CPA rows can be imported")
            language = values["language_code"]
            if len(lemma) > 300 or len(language) > 35:
                raise ValueError(f"Row {row_number}: lemma or language code exceeds its maximum length")
            normalized = unicodedata.normalize(
                "NFC", values.get("normalized_lemma") or lemma
            ).strip()
            if not normalized or len(normalized) > 300:
                raise ValueError(f"Row {row_number}: normalized lemma is empty or too long")

            entry_note = values.get("entry_grammatical_note") or None
            key = (lemma, normalized, language, dialect, entry_note or "")
            if key not in grouped:
                grouped[key] = {
                    "lemma": lemma, "normalized_lemma": normalized,
                    "language_code": language, "dialect_code": dialect,
                    "grammatical_note": entry_note, "senses": [],
                }
            sense_number_raw = values.get("sense_number") or str(len(grouped[key]["senses"]) + 1)
            try:
                sense_number = int(sense_number_raw)
            except ValueError as exc:
                raise ValueError(f"Row {row_number}: sense_number must be a positive integer") from exc
            if sense_number < 1 or sense_number > 999:
                raise ValueError(f"Row {row_number}: sense_number must be a positive integer between 1 and 999")
            if any(sense["sense_number"] == sense_number for sense in grouped[key]["senses"]):
                raise ValueError(f"Row {row_number}: duplicate sense number for lemma {lemma}")
            gloss = values["gloss"]
            gloss_language = values["gloss_language"]
            if len(gloss) > 500 or len(gloss_language) > 35:
                raise ValueError(f"Row {row_number}: gloss or gloss language exceeds its maximum length")
            grouped[key]["senses"].append({
                "sense_number": sense_number, "gloss": gloss,
                "gloss_language": gloss_language,
                "definition": values.get("definition") or None,
                "grammatical_note": values.get("sense_grammatical_note") or None,
                "evidence_note": values.get("evidence_note") or None,
            })
    except csv.Error as exc:
        raise ValueError(f"Malformed CSV: {exc}") from exc

    if not row_count:
        raise ValueError("CSV contains no data rows")
    for entry in grouped.values():
        entry["senses"].sort(key=lambda sense: sense["sense_number"])
    return list(grouped.values()), row_count


def _read_and_parse(file: UploadFile) -> tuple[bytes, list[dict[str, Any]], int]:
    import asyncio

    raw = asyncio.run(file.read(MAX_UPLOAD_BYTES + 1))
    try:
        entries, row_count = parse_dictionary_csv(raw)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    return raw, entries, row_count


def _validate_import_references(cursor, source_id: int, entry_license_id: int,
                                sense_license_id: int) -> None:
    source = cursor.execute(
        "SELECT id, language_scope FROM dictionary_sources WHERE id = %s",
        (source_id,),
    ).fetchone()
    if source is None:
        raise HTTPException(status_code=422, detail="Dictionary source does not exist")
    scopes = {part.strip().upper() for part in source["language_scope"].replace(";", ",").split(",")}
    if not ({"CPA", "CHRISTIAN PALESTINIAN ARAMAIC"} & scopes):
        raise HTTPException(status_code=422, detail="Dictionary source must explicitly declare CPA language scope")
    ids = cursor.execute(
        "SELECT id FROM licenses WHERE id = ANY(%s)",
        ([entry_license_id, sense_license_id],),
    ).fetchall()
    if {row["id"] for row in ids} != {entry_license_id, sense_license_id}:
        raise HTTPException(status_code=422, detail="Entry or sense license record does not exist")


@router.post("/preview")
async def preview_dictionary_csv(
    file: UploadFile = File(...),
    source_id: int = Form(..., gt=0),
    entry_license_id: int = Form(..., gt=0),
    sense_license_id: int = Form(..., gt=0),
    admin: dict[str, Any] = Depends(require_roles("admin")),
) -> dict[str, Any]:
    raw = await file.read(MAX_UPLOAD_BYTES + 1)
    try:
        entries, row_count = parse_dictionary_csv(raw)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    with _connect() as connection:
        with connection.cursor() as cursor:
            _validate_import_references(cursor, source_id, entry_license_id, sense_license_id)
            existing = cursor.execute(
                "SELECT id FROM dictionary_import_batches WHERE source_id = %s AND file_sha256 = %s",
                (source_id, hashlib.sha256(raw).hexdigest()),
            ).fetchone()
    return {
        "filename": (file.filename or "dictionary.csv")[:255],
        "sha256": hashlib.sha256(raw).hexdigest(),
        "source_id": source_id,
        "rows": row_count,
        "entries": len(entries),
        "senses": sum(len(entry["senses"]) for entry in entries),
        "duplicate_batch_id": existing["id"] if existing else None,
        "sample": entries[:5],
        "will_import_as": "pending_review",
    }


@router.post("", status_code=201)
async def commit_dictionary_csv(
    file: UploadFile = File(...),
    source_id: int = Form(..., gt=0),
    entry_license_id: int = Form(..., gt=0),
    sense_license_id: int = Form(..., gt=0),
    admin: dict[str, Any] = Depends(require_roles("admin")),
) -> dict[str, Any]:
    raw = await file.read(MAX_UPLOAD_BYTES + 1)
    try:
        entries, row_count = parse_dictionary_csv(raw)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    digest = hashlib.sha256(raw).hexdigest()
    filename = (file.filename or "dictionary.csv").replace("\\", "/").split("/")[-1][:255]
    with _connect() as connection:
        with connection.cursor() as cursor:
            _validate_import_references(cursor, source_id, entry_license_id, sense_license_id)
            prior = cursor.execute(
                "SELECT id FROM dictionary_import_batches WHERE source_id = %s AND file_sha256 = %s",
                (source_id, digest),
            ).fetchone()
            if prior:
                raise HTTPException(status_code=409, detail=f"CSV was already imported as batch #{prior['id']}")
            duplicates = cursor.execute(
                """SELECT de.normalized_lemma FROM dictionary_entries de
                   WHERE de.source_id = %s AND de.dialect_code = 'CPA'
                     AND de.normalized_lemma = ANY(%s)""",
                (source_id, [entry["normalized_lemma"] for entry in entries]),
            ).fetchall()
            if duplicates:
                names = sorted({row["normalized_lemma"] for row in duplicates})
                raise HTTPException(status_code=409, detail=f"Entries already exist for this source: {', '.join(names[:10])}")
            batch = cursor.execute(
                """INSERT INTO dictionary_import_batches
                   (source_id, entry_license_id, sense_license_id, filename,
                    file_sha256, row_count, entry_count, sense_count, created_by)
                   VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s)
                   RETURNING id""",
                (source_id, entry_license_id, sense_license_id, filename, digest,
                 row_count, len(entries), sum(len(entry["senses"]) for entry in entries),
                 admin["id"]),
            ).fetchone()
            batch_id = batch["id"]
            for entry in entries:
                cursor.execute(
                    """INSERT INTO dictionary_entries
                       (source_id, license_id, lemma, normalized_lemma, language_code,
                        gloss, grammatical_note, dialect_code, entry_status,
                        submitted_by, import_batch_id)
                       VALUES (%s, %s, %s, %s, %s, %s, %s, 'CPA', 'pending', %s, %s)
                       RETURNING id""",
                    (source_id, entry_license_id, entry["lemma"],
                     entry["normalized_lemma"], entry["language_code"],
                     entry["senses"][0]["gloss"], entry["grammatical_note"],
                     admin["id"], batch_id),
                )
                entry_id = cursor.fetchone()["id"]
                for sense in entry["senses"]:
                    cursor.execute(
                        """INSERT INTO dictionary_entry_senses
                           (dictionary_entry_id, sense_number, gloss, gloss_language,
                            definition, grammatical_note, evidence_note, license_id)
                           VALUES (%s, %s, %s, %s, %s, %s, %s, %s)""",
                        (entry_id, sense["sense_number"], sense["gloss"],
                         sense["gloss_language"], sense["definition"],
                         sense["grammatical_note"], sense["evidence_note"],
                         sense_license_id),
                    )
            _audit(cursor, admin["id"], "dictionary.csv_imported", None, {
                "batch_id": batch_id, "source_id": source_id, "file_sha256": digest,
                "row_count": row_count, "entry_count": len(entries),
                "sense_count": sum(len(entry["senses"]) for entry in entries),
            })
    return {
        "batch_id": batch_id, "status": "imported_pending_review",
        "rows": row_count, "entries": len(entries),
        "senses": sum(len(entry["senses"]) for entry in entries),
        "sha256": digest,
    }
