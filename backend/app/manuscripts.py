"""Manuscript catalog and institutional metadata API for M4."""
from __future__ import annotations

from datetime import date
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field, HttpUrl, field_validator, model_validator

from app.auth import _audit, _connect, require_roles

router = APIRouter(prefix="/api/v1", tags=["manuscript workspace"])


class InstitutionInput(BaseModel):
    name: str = Field(min_length=2, max_length=300)
    country_code: str | None = Field(default=None, pattern="^[A-Za-z]{2}$")
    website_uri: HttpUrl | None = None
    notes: str | None = Field(default=None, max_length=4000)

    @field_validator("country_code")
    @classmethod
    def normalize_country_code(cls, value: str | None) -> str | None:
        return value.upper() if value else value


class CollectionInput(BaseModel):
    institution_id: int = Field(gt=0)
    name: str = Field(min_length=2, max_length=300)
    shelfmark_prefix: str | None = Field(default=None, max_length=120)
    catalog_uri: HttpUrl | None = None
    notes: str | None = Field(default=None, max_length=4000)


class ManuscriptInput(BaseModel):
    collection_id: int = Field(gt=0)
    archival_source_id: int | None = Field(default=None, gt=0)
    shelfmark: str = Field(min_length=1, max_length=160)
    title: str = Field(min_length=2, max_length=500)
    language_codes: list[str] = Field(default_factory=list, max_length=20)
    script_description: str | None = Field(default=None, max_length=500)
    date_display: str | None = Field(default=None, max_length=160)
    date_earliest: date | None = None
    date_latest: date | None = None
    physical_description: str | None = Field(default=None, max_length=4000)
    catalog_uri: HttpUrl | None = None

    @model_validator(mode="after")
    def validate_date_range(self):
        if self.date_earliest and self.date_latest and self.date_earliest > self.date_latest:
            raise ValueError("date_earliest must not be later than date_latest")
        return self


class ManuscriptStatusInput(BaseModel):
    record_status: str = Field(pattern="^(draft|published|withdrawn)$")


def _url(value: Any) -> str | None:
    return str(value) if value is not None else None


@router.get("/institutions")
def list_institutions(
    limit: int = Query(default=50, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
) -> list[dict[str, Any]]:
    with _connect() as connection:
        rows = connection.execute(
            """SELECT id, name, country_code, website_uri, created_at
               FROM institutions ORDER BY name, id LIMIT %s OFFSET %s""",
            (limit, offset),
        ).fetchall()
    return [dict(row) for row in rows]


@router.get("/collections")
def list_collections(
    institution_id: int | None = Query(default=None, gt=0),
    limit: int = Query(default=50, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
) -> list[dict[str, Any]]:
    with _connect() as connection:
        rows = connection.execute(
            """SELECT c.id, c.institution_id, c.name, c.shelfmark_prefix,
                      c.catalog_uri, i.name AS institution_name
               FROM manuscript_collections c
               JOIN institutions i ON i.id = c.institution_id
               WHERE (%s::BIGINT IS NULL OR c.institution_id = %s)
               ORDER BY i.name, c.name, c.id LIMIT %s OFFSET %s""",
            (institution_id, institution_id, limit, offset),
        ).fetchall()
    return [dict(row) for row in rows]


@router.get("/manuscripts")
def list_published_manuscripts(
    collection_id: int | None = Query(default=None, gt=0),
    institution_id: int | None = Query(default=None, gt=0),
    limit: int = Query(default=50, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
) -> list[dict[str, Any]]:
    with _connect() as connection:
        rows = connection.execute(
            """SELECT id, collection_id, archival_source_id, shelfmark, title,
                      language_codes, script_description, date_display,
                      date_earliest, date_latest, physical_description, catalog_uri,
                      collection_name, institution_id, institution_name,
                      country_code, website_uri, created_at, updated_at
               FROM published_manuscript_catalog
               WHERE (%s::BIGINT IS NULL OR collection_id = %s)
                 AND (%s::BIGINT IS NULL OR institution_id = %s)
               ORDER BY institution_name, collection_name, shelfmark, id
               LIMIT %s OFFSET %s""",
            (collection_id, collection_id, institution_id, institution_id, limit, offset),
        ).fetchall()
    return [dict(row) for row in rows]


@router.get("/manuscripts/{manuscript_id}")
def get_published_manuscript(manuscript_id: int) -> dict[str, Any]:
    with _connect() as connection:
        row = connection.execute(
            """SELECT id, collection_id, archival_source_id, shelfmark, title,
                      language_codes, script_description, date_display,
                      date_earliest, date_latest, physical_description, catalog_uri,
                      collection_name, institution_id, institution_name,
                      country_code, website_uri, created_at, updated_at
               FROM published_manuscript_catalog WHERE id = %s""",
            (manuscript_id,),
        ).fetchone()
    if row is None:
        raise HTTPException(status_code=404, detail="Manuscript not found")
    return dict(row)


@router.get("/manuscripts/{manuscript_id}/pages")
def list_published_manuscript_pages(
    manuscript_id: int,
    limit: int = Query(default=100, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
) -> list[dict[str, Any]]:
    with _connect() as connection:
        manuscript = connection.execute(
            "SELECT id FROM published_manuscript_catalog WHERE id = %s",
            (manuscript_id,),
        ).fetchone()
        if manuscript is None:
            raise HTTPException(status_code=404, detail="Manuscript not found")
        rows = connection.execute(
            """SELECT id, source_id, manuscript_id, page_label, media_type,
                      width_px, height_px, license_id, folio_label, folio_side,
                      sequence_number, created_at
               FROM displayable_manuscript_pages
               WHERE manuscript_id = %s
               ORDER BY sequence_number NULLS LAST, id
               LIMIT %s OFFSET %s""",
            (manuscript_id, limit, offset),
        ).fetchall()
    return [dict(row) for row in rows]


@router.post("/admin/institutions", status_code=201)
def create_institution(
    payload: InstitutionInput,
    admin: dict[str, Any] = Depends(require_roles("admin")),
) -> dict[str, Any]:
    with _connect() as connection:
        with connection.cursor() as cursor:
            try:
                row = cursor.execute(
                    """INSERT INTO institutions (name, country_code, website_uri, notes)
                       VALUES (%s, %s, %s, %s)
                       RETURNING id, name, country_code, website_uri, created_at""",
                    (payload.name.strip(), payload.country_code, _url(payload.website_uri), payload.notes),
                ).fetchone()
            except Exception as exc:
                if getattr(exc, "sqlstate", None) == "23505":
                    raise HTTPException(status_code=409, detail="Institution already exists") from exc
                raise
            _audit(cursor, admin["id"], "manuscript.institution_created", None,
                   {"institution_id": row["id"]})
    return dict(row)


@router.post("/admin/collections", status_code=201)
def create_collection(
    payload: CollectionInput,
    admin: dict[str, Any] = Depends(require_roles("admin")),
) -> dict[str, Any]:
    with _connect() as connection:
        with connection.cursor() as cursor:
            if cursor.execute("SELECT id FROM institutions WHERE id = %s",
                              (payload.institution_id,)).fetchone() is None:
                raise HTTPException(status_code=404, detail="Institution not found")
            try:
                row = cursor.execute(
                    """INSERT INTO manuscript_collections
                       (institution_id, name, shelfmark_prefix, catalog_uri, notes)
                       VALUES (%s, %s, %s, %s, %s)
                       RETURNING id, institution_id, name, shelfmark_prefix, catalog_uri""",
                    (payload.institution_id, payload.name.strip(), payload.shelfmark_prefix,
                     _url(payload.catalog_uri), payload.notes),
                ).fetchone()
            except Exception as exc:
                if getattr(exc, "sqlstate", None) == "23505":
                    raise HTTPException(status_code=409, detail="Collection already exists") from exc
                raise
            _audit(cursor, admin["id"], "manuscript.collection_created", None,
                   {"collection_id": row["id"], "institution_id": payload.institution_id})
    return dict(row)


@router.post("/admin/manuscripts", status_code=201)
def create_manuscript(
    payload: ManuscriptInput,
    admin: dict[str, Any] = Depends(require_roles("admin")),
) -> dict[str, Any]:
    with _connect() as connection:
        with connection.cursor() as cursor:
            if cursor.execute("SELECT id FROM manuscript_collections WHERE id = %s",
                              (payload.collection_id,)).fetchone() is None:
                raise HTTPException(status_code=404, detail="Collection not found")
            if payload.archival_source_id is not None and cursor.execute(
                "SELECT id FROM archival_sources WHERE id = %s", (payload.archival_source_id,)
            ).fetchone() is None:
                raise HTTPException(status_code=404, detail="Archival source not found")
            try:
                row = cursor.execute(
                    """INSERT INTO manuscripts
                       (collection_id, archival_source_id, shelfmark, title,
                        language_codes, script_description, date_display,
                        date_earliest, date_latest, physical_description,
                        catalog_uri, created_by)
                       VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
                       RETURNING id, collection_id, archival_source_id, shelfmark,
                                 title, language_codes, record_status, created_at""",
                    (payload.collection_id, payload.archival_source_id, payload.shelfmark.strip(),
                     payload.title.strip(), payload.language_codes, payload.script_description,
                     payload.date_display, payload.date_earliest, payload.date_latest,
                     payload.physical_description, _url(payload.catalog_uri), admin["id"]),
                ).fetchone()
            except Exception as exc:
                if getattr(exc, "sqlstate", None) == "23505":
                    raise HTTPException(status_code=409, detail="Manuscript shelfmark already exists in this collection") from exc
                raise
            _audit(cursor, admin["id"], "manuscript.record_created", None,
                   {"manuscript_id": row["id"], "collection_id": payload.collection_id,
                    "initial_status": "draft"})
    return dict(row)


@router.get("/admin/manuscripts")
def list_admin_manuscripts(
    limit: int = Query(default=100, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    admin: dict[str, Any] = Depends(require_roles("admin")),
) -> list[dict[str, Any]]:
    with _connect() as connection:
        rows = connection.execute(
            """SELECT m.id, m.collection_id, m.archival_source_id, m.shelfmark,
                      m.title, m.language_codes, m.date_display, m.record_status,
                      c.name AS collection_name, i.name AS institution_name
               FROM manuscripts m
               JOIN manuscript_collections c ON c.id = m.collection_id
               JOIN institutions i ON i.id = c.institution_id
               ORDER BY m.updated_at DESC, m.id DESC LIMIT %s OFFSET %s""",
            (limit, offset),
        ).fetchall()
    return [dict(row) for row in rows]


@router.patch("/admin/manuscripts/{manuscript_id}/status")
def update_manuscript_status(
    manuscript_id: int,
    payload: ManuscriptStatusInput,
    admin: dict[str, Any] = Depends(require_roles("admin")),
) -> dict[str, Any]:
    with _connect() as connection:
        with connection.cursor() as cursor:
            row = cursor.execute(
                """UPDATE manuscripts SET record_status = %s, updated_at = NOW()
                   WHERE id = %s
                   RETURNING id, shelfmark, title, record_status, updated_at""",
                (payload.record_status, manuscript_id),
            ).fetchone()
            if row is None:
                raise HTTPException(status_code=404, detail="Manuscript not found")
            _audit(cursor, admin["id"], "manuscript.record_status_changed", None,
                   {"manuscript_id": manuscript_id, "record_status": payload.record_status})
    return dict(row)
