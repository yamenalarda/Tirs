"""CPA dictionary read and expert editorial API."""
from __future__ import annotations

from typing import Any
import unicodedata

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


class LicenseInput(BaseModel):
    license_code: str = Field(min_length=2, max_length=100)
    name: str = Field(min_length=2, max_length=300)
    rights_holder: str | None = Field(default=None, max_length=500)
    license_uri: str | None = Field(default=None, max_length=2000)
    terms_note: str | None = Field(default=None, max_length=4000)


class LicenseReviewInput(BaseModel):
    decision: str = Field(pattern="^(verify|reject)$")
    allows_display: bool = False
    allows_download: bool = False
    allows_redistribution: bool = False
    allows_training: bool = False
    attribution_required: bool = True
    reviewed_note: str = Field(min_length=5, max_length=2000)


class DictionarySourceInput(BaseModel):
    title: str = Field(min_length=2, max_length=500)
    bibliographic_citation: str = Field(min_length=5, max_length=3000)
    source_uri: str | None = Field(default=None, max_length=2000)
    license_id: int = Field(gt=0)
    language_scope: str = Field(default="unknown", min_length=2, max_length=300)
    source_type: str = Field(default="bibliographic", min_length=2, max_length=80)


class EntryInput(BaseModel):
    source_id: int = Field(gt=0)
    license_id: int = Field(gt=0)
    lemma: str = Field(min_length=1, max_length=300)
    normalized_lemma: str = Field(min_length=1, max_length=300)
    language_code: str = Field(min_length=2, max_length=35)
    dialect_code: str = Field(default="unknown", min_length=2, max_length=80)
    grammatical_note: str | None = Field(default=None, max_length=2000)
    senses: list[SenseInput] = Field(min_length=1, max_length=30)


@router.post("/admin/licenses", status_code=201)
def create_pending_license(
    payload: LicenseInput,
    admin: dict[str, Any] = Depends(require_roles("admin")),
) -> dict[str, Any]:
    """Register a rights record in pending/deny state; creation grants no permissions."""
    with _connect() as connection:
        with connection.cursor() as cursor:
            row = cursor.execute(
                """
                INSERT INTO licenses
                  (license_code, name, rights_holder, license_uri, terms_note)
                VALUES (%s, %s, %s, %s, %s)
                RETURNING id, license_code, review_status, allows_display,
                          allows_download, allows_redistribution, allows_training
                """,
                (payload.license_code, payload.name, payload.rights_holder,
                 payload.license_uri, payload.terms_note),
            ).fetchone()
            _audit(cursor, admin["id"], "rights.license_record_created", None,
                   {"license_id": row["id"], "license_code": payload.license_code,
                    "initial_status": "pending"})
    return dict(row)


@router.post("/admin/licenses/{license_id}/review")
def review_license(
    license_id: int,
    payload: LicenseReviewInput,
    admin: dict[str, Any] = Depends(require_roles("admin")),
) -> dict[str, Any]:
    """Record an explicit rights decision; all permissions default to denied."""
    status = "verified" if payload.decision == "verify" else "rejected"
    permissions = (
        payload.allows_display, payload.allows_download,
        payload.allows_redistribution, payload.allows_training,
    )
    if payload.decision == "reject" and any(permissions):
        raise HTTPException(status_code=422, detail="Rejected rights records cannot grant permissions")
    with _connect() as connection:
        with connection.cursor() as cursor:
            row = cursor.execute(
                """
                UPDATE licenses
                SET review_status = %s, allows_display = %s, allows_download = %s,
                    allows_redistribution = %s, allows_training = %s,
                    attribution_required = %s, reviewed_by = %s, reviewed_at = NOW()
                WHERE id = %s AND review_status = 'pending'
                RETURNING id, license_code, review_status, allows_display,
                          allows_download, allows_redistribution, allows_training
                """,
                (status, *permissions, payload.attribution_required,
                 f"admin:{admin['id']} — {payload.reviewed_note}", license_id),
            ).fetchone()
            if row is None:
                raise HTTPException(status_code=404, detail="Pending license record not found")
            _audit(cursor, admin["id"], "rights.license_record_reviewed", None,
                   {"license_id": license_id, "decision": payload.decision, "permissions": {
                       "display": payload.allows_display, "download": payload.allows_download,
                       "redistribution": payload.allows_redistribution,
                       "training": payload.allows_training,
                   }, "note": payload.reviewed_note})
    return dict(row)


@router.post("/admin/dictionary/sources", status_code=201)
def create_dictionary_source(
    payload: DictionarySourceInput,
    admin: dict[str, Any] = Depends(require_roles("admin")),
) -> dict[str, Any]:
    """Register a bibliography/source record without implying that it is CPA or reusable."""
    with _connect() as connection:
        with connection.cursor() as cursor:
            license_row = cursor.execute(
                "SELECT id FROM licenses WHERE id = %s", (payload.license_id,)
            ).fetchone()
            if license_row is None:
                raise HTTPException(status_code=422, detail="License record does not exist")
            row = cursor.execute(
                """
                INSERT INTO dictionary_sources
                  (title, bibliographic_citation, source_uri, license_id,
                   language_scope, source_type)
                VALUES (%s, %s, %s, %s, %s, %s)
                RETURNING id, title, language_scope, source_type, license_id
                """,
                (payload.title, payload.bibliographic_citation, payload.source_uri,
                 payload.license_id, payload.language_scope, payload.source_type),
            ).fetchone()
            _audit(cursor, admin["id"], "dictionary.source_registered", None,
                   {"source_id": row["id"], "language_scope": payload.language_scope,
                    "source_type": payload.source_type})
    return dict(row)


@router.get("/admin/licenses")
def list_rights_records(
    admin: dict[str, Any] = Depends(require_roles("admin")),
) -> list[dict[str, Any]]:
    """List rights records for the administrative review queue."""
    with _connect() as connection:
        rows = connection.execute(
            """
            SELECT id, license_code, name, rights_holder, license_uri, terms_note,
                   allows_display, allows_download, allows_redistribution,
                   allows_training, attribution_required, review_status,
                   reviewed_by, reviewed_at, created_at
            FROM licenses ORDER BY created_at DESC, id DESC
            """
        ).fetchall()
    return [dict(row) for row in rows]


@router.get("/admin/dictionary/sources")
def list_dictionary_sources(
    admin: dict[str, Any] = Depends(require_roles("admin")),
) -> list[dict[str, Any]]:
    """List registered dictionary sources and their rights-review state."""
    with _connect() as connection:
        rows = connection.execute(
            """
            SELECT ds.id, ds.title, ds.bibliographic_citation, ds.source_uri,
                   ds.language_scope, ds.source_type, ds.license_id,
                   l.name AS license_name, l.review_status AS license_status,
                   l.allows_display
            FROM dictionary_sources ds
            JOIN licenses l ON l.id = ds.license_id
            ORDER BY ds.id DESC
            """
        ).fetchall()
    return [dict(row) for row in rows]


@router.get("/expert/dictionary/sources")
def list_expert_dictionary_sources(
    expert: dict[str, Any] = Depends(require_roles("expert", "admin")),
) -> list[dict[str, Any]]:
    """List sources available for expert submissions, including their rights status."""
    with _connect() as connection:
        rows = connection.execute(
            """
            SELECT ds.id, ds.title, ds.language_scope, ds.source_type,
                   ds.license_id, l.review_status AS license_status,
                   l.allows_display
            FROM dictionary_sources ds
            JOIN licenses l ON l.id = ds.license_id
            ORDER BY ds.title, ds.id
            """
        ).fetchall()
    return [dict(row) for row in rows]


@router.get("/dictionary/licenses/eligible")
def list_eligible_dictionary_licenses() -> list[dict[str, Any]]:
    """Expose only verified display licenses as selectable attribution records."""
    with _connect() as connection:
        rows = connection.execute(
            """
            SELECT id, license_code, name, rights_holder, license_uri,
                   attribution_required
            FROM licenses
            WHERE review_status = 'verified' AND allows_display = TRUE
            ORDER BY name, id
            """
        ).fetchall()
    return [dict(row) for row in rows]


@router.get("/expert/dictionary/entries")
def list_pending_entries(
    expert: dict[str, Any] = Depends(require_roles("expert", "admin")),
) -> list[dict[str, Any]]:
    """List pending CPA entries for independent expert review."""
    normalized_query = unicodedata.normalize("NFC", q.strip())
    pattern = normalized_query if match == "exact" else (f"{normalized_query}%" if match == "prefix" else f"%{normalized_query}%")
    with _connect() as connection:
        rows = connection.execute(
            """
            SELECT de.id, de.lemma, de.normalized_lemma, de.language_code,
                   de.dialect_code, de.grammatical_note, de.submitted_by,
                   ds.title AS source_title, ds.bibliographic_citation,
                   el.review_status AS entry_license_status,
                   el.allows_display AS entry_allows_display,
                   sl.review_status AS source_license_status,
                   sl.allows_display AS source_allows_display,
                   COALESCE(
                     json_agg(json_build_object(
                       'id', s.id, 'sense_number', s.sense_number,
                       'gloss', s.gloss, 'gloss_language', s.gloss_language,
                       'definition', s.definition, 'evidence_note', s.evidence_note,
                       'license_id', s.license_id,
                       'license_status', sel.review_status,
                       'allows_display', sel.allows_display
                     ) ORDER BY s.sense_number)
                     FILTER (WHERE s.id IS NOT NULL), '[]'::json
                   ) AS senses
            FROM dictionary_entries de
            JOIN dictionary_sources ds ON ds.id = de.source_id
            JOIN licenses el ON el.id = de.license_id
            JOIN licenses sl ON sl.id = ds.license_id
            LEFT JOIN dictionary_entry_senses s ON s.dictionary_entry_id = de.id
            LEFT JOIN licenses sel ON sel.id = s.license_id
            WHERE de.entry_status = 'pending' AND de.dialect_code = 'CPA'
            GROUP BY de.id, ds.id, el.id, sl.id
            ORDER BY de.created_at, de.id
            LIMIT 100
            """
        ).fetchall()
    return [dict(row) for row in rows]


@router.get("/dictionary/entries")
def search_entries(
    q: str = Query(min_length=1, max_length=100),
    dialect: str = Query(default="CPA", min_length=2, max_length=80),
    match: str = Query(default="contains", pattern="^(exact|prefix|contains)$"),
    limit: int = Query(default=25, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
) -> list[dict[str, Any]]:
    """Return reviewed CPA entries with explicit match mode and verified display rights."""
    normalized_query = unicodedata.normalize("NFC", q.strip())
    pattern = normalized_query if match == "exact" else (f"{normalized_query}%" if match == "prefix" else f"%{normalized_query}%")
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
            ORDER BY CASE WHEN de.normalized_lemma = %s THEN 0
                          WHEN de.normalized_lemma ILIKE %s THEN 1 ELSE 2 END,
                     de.normalized_lemma, de.id
            LIMIT %s OFFSET %s
            """,
            (dialect, pattern, normalized_query, f"{normalized_query}%", limit, offset),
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
                "SELECT id, language_scope FROM dictionary_sources WHERE id = %s",
                (payload.source_id,),
            ).fetchone()
            if source is None:
                raise HTTPException(status_code=422, detail="Dictionary source does not exist")
            declared_scopes = {
                part.strip().upper()
                for part in source["language_scope"].replace(";", ",").split(",")
            }
            if payload.dialect_code.upper() != "CPA" or not (
                {"CPA", "CHRISTIAN PALESTINIAN ARAMAIC"} & declared_scopes
            ):
                raise HTTPException(
                    status_code=422,
                    detail="A source explicitly scoped to CPA is required for CPA entries",
                )
            cursor.execute(
                """
                INSERT INTO dictionary_entries
                  (source_id, license_id, lemma, normalized_lemma, language_code, gloss,
                   grammatical_note, dialect_code, entry_status, submitted_by)
                VALUES (%s, %s, %s, %s, %s, %s, %s, %s, 'pending', %s)
                RETURNING id
                """,
                (payload.source_id, payload.license_id, payload.lemma,
                 payload.normalized_lemma, payload.language_code, payload.senses[0].gloss,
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
            _audit(cursor, expert["id"], "dictionary.entry_submitted", None,
                   {"entry_id": entry_id, "dialect_code": payload.dialect_code,
                    "sense_count": len(payload.senses)})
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
            _audit(cursor, expert["id"], f"dictionary.entry_{target_status}", None,
                   {"entry_id": entry_id})
    return {"id": entry_id, "status": target_status}
