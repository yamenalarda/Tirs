"""Public scholarly read API plus authenticated account and research routes."""
from __future__ import annotations

import os
from typing import Any

import psycopg
from fastapi import FastAPI, HTTPException, Query
from psycopg.rows import dict_row

app = FastAPI(
    title="Tirs API",
    description="License-aware scholarly metadata, accounts, dictionary, and manuscript research.",
    version="0.4.0",
)


def _fetch_all(query: str, params: tuple[Any, ...] = ()) -> list[dict[str, Any]]:
    """Run a parameterized read query and return dictionary rows."""
    url = os.environ.get("DATABASE_URL")
    if not url:
        raise HTTPException(status_code=503, detail="Database is not configured")
    url = url.replace("postgresql+psycopg://", "postgresql://", 1)
    try:
        with psycopg.connect(
            url,
            row_factory=dict_row,
            connect_timeout=5,
            prepare_threshold=None,
        ) as connection:
            with connection.cursor() as cursor:
                cursor.execute(query, params)
                return list(cursor.fetchall())
    except psycopg.Error as exc:
        raise HTTPException(status_code=503, detail="Database is temporarily unavailable") from exc


def _fetch_one(query: str, params: tuple[Any, ...] = ()) -> dict[str, Any] | None:
    rows = _fetch_all(query, params)
    return rows[0] if rows else None


@app.get("/", tags=["status"])
def root() -> dict[str, str]:
    return {"name": "Tirs API", "status": "development"}


@app.get("/health", tags=["status"])
def health() -> dict[str, str]:
    return {"status": "ok"}

@app.get("/health/ready", tags=["status"])
def readiness() -> dict[str, str]:
    """Report readiness only when the configured PostgreSQL database is reachable."""
    database_url = os.environ.get("DATABASE_URL")
    if not database_url:
        raise HTTPException(status_code=503, detail="Database is not configured")
    database_url = database_url.replace("postgresql+psycopg://", "postgresql://", 1)
    try:
        with psycopg.connect(
            database_url,
            connect_timeout=5,
            prepare_threshold=None,
        ) as connection:
            connection.execute("SELECT 1")
    except psycopg.Error as exc:
        raise HTTPException(status_code=503, detail="Database is not ready") from exc
    return {"status": "ready", "database": "ok"}


@app.get("/api/v1/licenses", tags=["scholarly metadata"])
def list_licenses(limit: int = Query(default=50, ge=1, le=100),
                  offset: int = Query(default=0, ge=0)) -> list[dict[str, Any]]:
    return _fetch_all(
        """SELECT id, license_code, name, rights_holder, license_uri,
                  allows_display, allows_download, allows_redistribution,
                  allows_training, attribution_required, review_status,
                  reviewed_by, reviewed_at, created_at
           FROM licenses ORDER BY id LIMIT %s OFFSET %s""", (limit, offset))


@app.get("/api/v1/sources", tags=["scholarly metadata"])
def list_archival_sources(limit: int = Query(default=50, ge=1, le=100),
                          offset: int = Query(default=0, ge=0)) -> list[dict[str, Any]]:
    return _fetch_all(
        """SELECT id, institution, collection_name, shelfmark, title,
                  catalog_uri, bibliographic_citation, notes, created_at
           FROM archival_sources ORDER BY id LIMIT %s OFFSET %s""", (limit, offset))


@app.get("/api/v1/manuscript-pages", tags=["scholarly metadata"])
def list_displayable_pages(limit: int = Query(default=50, ge=1, le=100),
                           offset: int = Query(default=0, ge=0)) -> list[dict[str, Any]]:
    return _fetch_all(
        """SELECT id, source_id, page_label, media_type, width_px, height_px,
                  license_id, storage_backend, created_at
           FROM displayable_manuscript_pages ORDER BY id LIMIT %s OFFSET %s""",
        (limit, offset))


@app.get("/api/v1/manuscript-pages/{page_id}", tags=["scholarly metadata"])
def get_displayable_page(page_id: int) -> dict[str, Any]:
    page = _fetch_one(
        """SELECT id, source_id, page_label, media_type, width_px, height_px,
                  license_id, created_at
           FROM displayable_manuscript_pages WHERE id = %s""", (page_id,))
    if page is None:
        raise HTTPException(status_code=404, detail="Manuscript page not found")
    return page


@app.get("/api/v1/manuscript-pages/{page_id}/lines", tags=["scholarly metadata"])
def list_displayable_page_lines(page_id: int,
    limit: int = Query(default=200, ge=1, le=500),
    offset: int = Query(default=0, ge=0)) -> list[dict[str, Any]]:
    return _fetch_all(
        """SELECT pl.id, pl.page_id, pl.line_number, pl.baseline, pl.polygon, pl.created_at
           FROM page_lines AS pl JOIN displayable_manuscript_pages AS dp ON dp.id = pl.page_id
           WHERE pl.page_id = %s AND pl.review_status IN ('legacy', 'reviewed') ORDER BY pl.line_number, pl.id LIMIT %s OFFSET %s""",
        (page_id, limit, offset))


@app.get("/api/v1/manuscript-pages/{page_id}/transcriptions", tags=["scholarly text"])
def list_reviewed_page_transcriptions(page_id: int,
    limit: int = Query(default=200, ge=1, le=500),
    offset: int = Query(default=0, ge=0)) -> list[dict[str, Any]]:
    return _fetch_all(
        """SELECT pl.id AS line_id, pl.line_number, tr.id AS revision_id,
                  tr.revision_number, tr.text_syriac, tr.transliteration_ar,
                  tr.transliteration_latn, tr.origin, tr.created_at
           FROM page_lines AS pl
           JOIN displayable_manuscript_pages AS dp ON dp.id = pl.page_id
           JOIN transcription_revisions AS tr ON tr.page_line_id = pl.id
           JOIN licenses AS text_license ON text_license.id = tr.transcription_license_id
           WHERE pl.page_id = %s AND pl.review_status IN ('legacy', 'reviewed')
             AND tr.review_status = 'reviewed'
             AND text_license.review_status = 'verified'
             AND text_license.allows_display = TRUE
           ORDER BY pl.line_number, tr.revision_number DESC, tr.id
           LIMIT %s OFFSET %s""", (page_id, limit, offset))


@app.get("/api/v1/transcription-revisions/{revision_id}/annotations", tags=["scholarly text"])
def list_reviewed_transcription_annotations(revision_id: int,
    limit: int = Query(default=100, ge=1, le=500),
    offset: int = Query(default=0, ge=0)) -> list[dict[str, Any]]:
    return _fetch_all(
        """SELECT ta.id, ta.revision_id, ta.start_offset, ta.end_offset,
                  ta.segment_text, ta.reading_status, ta.note, ta.created_at
           FROM transcription_annotations AS ta
           JOIN transcription_revisions AS tr ON tr.id = ta.revision_id
           JOIN licenses AS text_license ON text_license.id = tr.transcription_license_id
           JOIN page_lines AS pl ON pl.id = tr.page_line_id
           JOIN displayable_manuscript_pages AS dp ON dp.id = pl.page_id
           WHERE ta.revision_id = %s AND pl.review_status IN ('legacy', 'reviewed')
             AND tr.review_status = 'reviewed'
             AND text_license.review_status = 'verified'
             AND text_license.allows_display = TRUE
           ORDER BY ta.start_offset, ta.id LIMIT %s OFFSET %s""",
        (revision_id, limit, offset))


@app.get("/api/v1/bibliography", tags=["scholarly metadata"])
def list_open_bibliography(limit: int = Query(default=50, ge=1, le=100),
                           offset: int = Query(default=0, ge=0)) -> list[dict[str, Any]]:
    return _fetch_all(
        """SELECT rb.id, rb.citation_key, rb.title, rb.creators, rb.publisher,
                  rb.publication_date, rb.doi, rb.source_uri, rb.resource_type,
                  rb.language_codes, rb.notes, l.name AS license_name,
                  l.license_uri, l.attribution_required
           FROM research_bibliography AS rb JOIN licenses AS l ON l.id = rb.license_id
           WHERE l.review_status = 'verified' AND l.allows_display = TRUE
           ORDER BY rb.publication_date DESC NULLS LAST, rb.title, rb.id
           LIMIT %s OFFSET %s""", (limit, offset))


from app.auth import router as auth_router  # noqa: E402
from app.dictionary import router as dictionary_router  # noqa: E402
from app.manuscripts import router as manuscripts_router  # noqa: E402
from app.transcriptions import router as transcriptions_router  # noqa: E402
from app.htr import router as htr_router  # noqa: E402
from app.htr_registry import router as htr_registry_router  # noqa: E402
from app.dictionary_import import router as dictionary_import_router  # noqa: E402
from app.translation import router as translation_router  # noqa: E402
from app.translation_validation_api import router as translation_validation_router  # noqa: E402
from app.tei_export import router as tei_export_router  # noqa: E402
from app.storage_diagnostics import router as storage_diagnostics_router  # noqa: E402

app.include_router(auth_router)
app.include_router(dictionary_router)
app.include_router(manuscripts_router)
app.include_router(transcriptions_router)
app.include_router(htr_router)
app.include_router(htr_registry_router)
app.include_router(dictionary_import_router)
app.include_router(translation_router)
app.include_router(translation_validation_router)
app.include_router(tei_export_router)
app.include_router(storage_diagnostics_router)
