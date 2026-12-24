"""CPA dictionary read and expert editorial API."""
from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field

from app.auth import _audit, _connect, require_roles

router = APIRouter(prefix="/api/v1", tags=["CPA dictionary"])


class SenseInput(BaseModel):
    sense_number: int = Field(ge=1)
    gloss: str = Field(min_length=1, max_length=500)
    gloss_language: str = Field(min_length=2, max_length=35)
    definition: str | None = Field(default=None, max_length=4000)
    grammatical_note: str | None = Field(default=None, max_length=2000)
    evidence_note: str | None = Field(default=None, max_length=4000)
    license_id: int = Field(gt=0)


class EntryInput(BaseModel):
    source_id: int = Field(gt=0)
    license_id: int = Field(gt=0)
    lemma: str = Field(min_length=1, max_length=300)
    normalized_lemma: str = Field(min_length=1, max_length=300)
    language_code: str = Field(min_length=2, max_length=35)
    dialect_code: str = Field(default="unknown", min_length=2, max_length=80)
    grammatical_note: str | None = Field(default=None, max_length=2000)
    senses: list[SenseInput] = Field(min_length=1, max_length=30)


@router.get("/dictionary/entries")
def search_entries(
    q: str = Query(min_length=1, max_length=100),
    dialect: str = Query(default="CPA", min_length=2, max_length=80),
    limit: int = Query(default=25, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
) -> list[dict[str, Any]]:
    """Return reviewed CPA entries only when entry and source display rights are verified."""
    with _connect() as connection:
        rows = connection.execute(
            """
            SELECT de.id, de.lemma, de.normalized_lemma, de.language_code,
                   de.dialect_code, de.grammatical_note,
                   ds.title AS source_title, ds.bibliographic_citation,
                   ds.source_uri,
                   COALESCE(
                     json_agg(json_build_object(
                       'id', s.id, 'sense_number', s.sense_number,
                       'gloss', s.gloss, 'gloss_language', s.gloss_language,
                       'definition', s.definition,
                       'grammatical_note', s.grammatical_note,
                       'evidence_note', s.evidence_note
                     ) ORDER BY s.sense_number)
                     FILTER (WHERE s.id IS NOT NULL), '[]'::json
                   ) AS senses
            FROM dictionary_entries de
            JOIN dictionary_sources ds ON ds.id = de.source_id
            JOIN licenses el ON el.id = de.license_id
            JOIN licenses sl ON sl.id = ds.license_id
            LEFT JOIN dictionary_entry_senses s
              ON s.dictionary_entry_id = de.id AND s.sense_status = 'reviewed'
            LEFT JOIN licenses sel ON sel.id = s.license_id
            WHERE de.entry_status = 'reviewed'
              AND de.dialect_code = %s
              AND el.review_status = 'verified' AND el.allows_display = TRUE
              AND sl.review_status = 'verified' AND sl.allows_display = TRUE
              AND (s.id IS NULL OR (sel.review_status = 'verified' AND sel.allows_display = TRUE))
              AND de.normalized_lemma ILIKE %s
            GROUP BY de.id, ds.id
            ORDER BY de.normalized_lemma, de.id
            LIMIT %s OFFSET %s
            """,
            (dialect, f"%{q}%", limit, offset),
        ).fetchall()
    return [dict(row) for row in rows]


@router.post("/expert/dictionary/entries", status_code=201)
def submit_entry(
    payload: EntryInput,
    expert: dict[str, Any] = Depends(require_roles("expert", "admin")),
) -> dict[str, Any]:
    """Submit a sourced entry and its senses as pending; submission never publishes."""
    with _connect() as connection:
        with connection.cursor() as cursor:
            source = cursor.execute(
                "SELECT id FROM dictionary_sources WHERE id = %s", (payload.source_id,)
            ).fetchone()
            if source is None:
                raise HTTPException(status_code=422, detail="Dictionary source does not exist")
            cursor.execute(
                """
                INSERT INTO dictionary_entries
                  (source_id, license_id, lemma, normalized_lemma, language_code,
                   grammatical_note, dialect_code, entry_status, submitted_by)
                VALUES (%s, %s, %s, %s, %s, %s, %s, 'pending', %s)
                RETURNING id
                """,
                (payload.source_id, payload.license_id, payload.lemma,
                 payload.normalized_lemma, payload.language_code,
                 payload.grammatical_note, payload.dialect_code, expert["id"]),
            )
            entry_id = cursor.fetchone()["id"]
            for sense in payload.senses:
                cursor.execute(
                    """
                    INSERT INTO dictionary_entry_senses
                      (dictionary_entry_id, sense_number, gloss, gloss_language,
                       definition, grammatical_note, evidence_note, license_id)
                    VALUES (%s, %s, %s, %s, %s, %s, %s, %s)
                    """,
                    (entry_id, sense.sense_number, sense.gloss, sense.gloss_language,
                     sense.definition, sense.grammatical_note, sense.evidence_note,
                     sense.license_id),
                )
            _audit(cursor, expert["id"], "dictionary.entry_submitted", entry_id,
                   {"dialect_code": payload.dialect_code, "sense_count": len(payload.senses)})
    return {"id": entry_id, "status": "pending_review"}


@router.post("/expert/dictionary/entries/{entry_id}/review")
def review_entry(
    entry_id: int,
    decision: str = Query(pattern="^(approve|reject)$"),
    expert: dict[str, Any] = Depends(require_roles("expert", "admin")),
) -> dict[str, Any]:
    """Approve only when entry, source, and every sense has verified display rights."""
    target_status = "reviewed" if decision == "approve" else "rejected"
    with _connect() as connection:
        with connection.cursor() as cursor:
            row = cursor.execute(
                """
                SELECT de.id, de.submitted_by,
                       el.review_status AS entry_license_status, el.allows_display AS entry_display,
                       sl.review_status AS source_license_status, sl.allows_display AS source_display,
                       (SELECT COUNT(*) FROM dictionary_entry_senses s
                        WHERE s.dictionary_entry_id = de.id) AS sense_count,
                       (SELECT COUNT(*) FROM dictionary_entry_senses s
                        JOIN licenses l ON l.id = s.license_id
                        WHERE s.dictionary_entry_id = de.id
                          AND s.sense_status = 'pending'
                          AND l.review_status = 'verified' AND l.allows_display = TRUE) AS eligible_senses
                FROM dictionary_entries de
                JOIN licenses el ON el.id = de.license_id
                JOIN dictionary_sources ds ON ds.id = de.source_id
                JOIN licenses sl ON sl.id = ds.license_id
                WHERE de.id = %s
                FOR UPDATE OF de
                """,
                (entry_id,),
            ).fetchone()
            if row is None:
                raise HTTPException(status_code=404, detail="Dictionary entry not found")
            if row["submitted_by"] == expert["id"]:
                raise HTTPException(status_code=403, detail="An expert cannot approve their own entry")
            if decision == "approve" and not (
                row["entry_license_status"] == "verified" and row["entry_display"]
                and row["source_license_status"] == "verified" and row["source_display"]
                and row["sense_count"] > 0 and row["eligible_senses"] == row["sense_count"]
            ):
                raise HTTPException(status_code=409, detail="Entry, source, and all senses need verified display rights")
            cursor.execute(
                """
                UPDATE dictionary_entries
                SET entry_status = %s, reviewed_by = %s, reviewed_at = NOW()
                WHERE id = %s AND entry_status = 'pending'
                """,
                (target_status, expert["id"], entry_id),
            )
            if cursor.rowcount != 1:
                raise HTTPException(status_code=409, detail="Entry is not pending review")
            if decision == "approve":
                cursor.execute(
                    """
                    UPDATE dictionary_entry_senses
                    SET sense_status = 'reviewed', reviewed_by = %s, reviewed_at = NOW()
                    WHERE dictionary_entry_id = %s AND sense_status = 'pending'
                    """,
                    (expert["id"], entry_id),
                )
            _audit(cursor, expert["id"], f"dictionary.entry_{target_status}", entry_id, {})
    return {"id": entry_id, "status": target_status}
