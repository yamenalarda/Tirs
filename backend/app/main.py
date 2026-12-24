"""Public scholarly read API plus authenticated account and administration routes.

Scholarly write/review workflows remain disabled until their expert-review
and provenance safeguards are implemented.
"""
from __future__ import annotations

import os
from typing import Any

import psycopg
from fastapi import FastAPI, HTTPException, Query
from psycopg.rows import dict_row

app = FastAPI(
    title="Tirs API",
    description="License-aware scholarly metadata and role-based account services.",
    version="0.3.0",
)


def _fetch_all(query: str, params: tuple[Any, ...] = ()) -> list[dict[str, Any]]:
    """Run a parameterized read query and return dictionary rows."""
    url = os.environ.get("DATABASE_URL")
    if not url:
        raise HTTPException(status_code=503, detail="Database is not configured")

    url = url.replace("postgresql+psycopg://", "postgresql://", 1)
    try:
        with psycopg.connect(url, row_factory=dict_row) as connection:
            with connection.cursor() as cursor:
                cursor.execute(query, params)
                return list(cursor.fetchall())
    except psycopg.Error as exc:
        raise HTTPException(
            status_code=503,
            detail="Database is temporarily unavailable",
        ) from exc


def _fetch_one(query: str, params: tuple[Any, ...] = ()) -> dict[str, Any] | None:
    rows = _fetch_all(query, params)
    return rows[0] if rows else None


@app.get("/", tags=["status"])
def root() -> dict[str, str]:
    return {"name": "Tirs API", "status": "development"}


@app.get("/health", tags=["status"])
def health() -> dict[str, str]:
    return {"status": "ok"}


@app.get("/api/v1/licenses", tags=["scholarly metadata"])
def list_licenses(
    limit: int = Query(default=50, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
) -> list[dict[str, Any]]:
    """List license records; this endpoint does not grant or change permissions."""
    return _fetch_all(
        """
        SELECT id, license_code, name, rights_holder, license_uri,
               allows_display, allows_download, allows_redistribution,
               allows_training, attribution_required, review_status,
               reviewed_by, reviewed_at, created_at
        FROM licenses
        ORDER BY id
        LIMIT %s OFFSET %s
        """,
        (limit, offset),
    )


@app.get("/api/v1/sources", tags=["scholarly metadata"])
def list_archival_sources(
    limit: int = Query(default=50, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
) -> list[dict[str, Any]]:
    """List archival catalogue metadata without exposing manuscript images."""
    return _fetch_all(
        """
        SELECT id, institution, collection_name, shelfmark, title,
               catalog_uri, bibliographic_citation, notes, created_at
        FROM archival_sources
        ORDER BY id
        LIMIT %s OFFSET %s
        """,
        (limit, offset),
    )


@app.get("/api/v1/manuscript-pages", tags=["scholarly metadata"])
def list_displayable_pages(
    limit: int = Query(default=50, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
) -> list[dict[str, Any]]:
    """Return only pages allowed by the verified display-license view."""
    return _fetch_all(
        """
        SELECT id, source_id, page_label, media_type, width_px, height_px,
               license_id, created_at
        FROM displayable_manuscript_pages
        ORDER BY id
        LIMIT %s OFFSET %s
        """,
        (limit, offset),
    )


@app.get("/api/v1/manuscript-pages/{page_id}", tags=["scholarly metadata"])
def get_displayable_page(page_id: int) -> dict[str, Any]:
    """Fetch a single page only when its license permits public display."""
    page = _fetch_one(
        """
        SELECT id, source_id, page_label, media_type, width_px, height_px,
               license_id, created_at
        FROM displayable_manuscript_pages
        WHERE id = %s
        """,
        (page_id,),
    )
    if page is None:
        raise HTTPException(status_code=404, detail="Manuscript page not found")
    return page


@app.get("/api/v1/manuscript-pages/{page_id}/lines", tags=["scholarly metadata"])
def list_displayable_page_lines(
    page_id: int,
    limit: int = Query(default=200, ge=1, le=500),
    offset: int = Query(default=0, ge=0),
) -> list[dict[str, Any]]:
    """Return line geometry only for pages whose display license is verified."""
    return _fetch_all(
        """
        SELECT pl.id, pl.page_id, pl.line_number, pl.baseline, pl.polygon,
               pl.created_at
        FROM page_lines AS pl
        JOIN displayable_manuscript_pages AS dp ON dp.id = pl.page_id
        WHERE pl.page_id = %s
        ORDER BY pl.line_number, pl.id
        LIMIT %s OFFSET %s
        """,
        (page_id, limit, offset),
    )


@app.get("/api/v1/manuscript-pages/{page_id}/transcriptions", tags=["scholarly text"])
def list_reviewed_page_transcriptions(
    page_id: int,
    limit: int = Query(default=200, ge=1, le=500),
    offset: int = Query(default=0, ge=0),
) -> list[dict[str, Any]]:
    """Return reviewed transcription revisions for displayable manuscript pages only."""
    return _fetch_all(
        """
        SELECT pl.id AS line_id, pl.line_number, tr.id AS revision_id,
               tr.revision_number, tr.text_syriac, tr.transliteration_ar,
               tr.transliteration_latn, tr.origin, tr.created_at
        FROM page_lines AS pl
        JOIN displayable_manuscript_pages AS dp ON dp.id = pl.page_id
        JOIN transcription_revisions AS tr ON tr.page_line_id = pl.id
        WHERE pl.page_id = %s AND tr.review_status = 'reviewed'
        ORDER BY pl.line_number, tr.revision_number DESC, tr.id
        LIMIT %s OFFSET %s
        """,
        (page_id, limit, offset),
    )


@app.get("/api/v1/dictionary/entries", tags=["scholarly text"])
def search_dictionary_entries(
    q: str = Query(min_length=1, max_length=100),
    limit: int = Query(default=25, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
) -> list[dict[str, Any]]:
    """Search only dictionary entries whose display rights have been verified."""
    return _fetch_all(
        """
        SELECT de.id, de.lemma, de.normalized_lemma, de.language_code,
               de.gloss, de.grammatical_note, ds.title AS source_title,
               ds.bibliographic_citation, ds.source_uri
        FROM dictionary_entries AS de
        JOIN dictionary_sources AS ds ON ds.id = de.source_id
        JOIN licenses AS entry_license ON entry_license.id = de.license_id
        JOIN licenses AS source_license ON source_license.id = ds.license_id
        WHERE entry_license.review_status = 'verified'
          AND entry_license.allows_display = TRUE
          AND source_license.review_status = 'verified'
          AND source_license.allows_display = TRUE
          AND de.normalized_lemma ILIKE %s
        ORDER BY de.normalized_lemma, de.id
        LIMIT %s OFFSET %s
        """,
        (f"%{q}%", limit, offset),
    )


@app.get(
    "/api/v1/transcription-revisions/{revision_id}/annotations",
    tags=["scholarly text"],
)
def list_reviewed_transcription_annotations(
    revision_id: int,
    limit: int = Query(default=100, ge=1, le=500),
    offset: int = Query(default=0, ge=0),
) -> list[dict[str, Any]]:
    """Return annotations only for reviewed text on displayable pages."""
    return _fetch_all(
        """
        SELECT ta.id, ta.revision_id, ta.start_offset, ta.end_offset,
               ta.segment_text, ta.reading_status, ta.note, ta.created_at
        FROM transcription_annotations AS ta
        JOIN transcription_revisions AS tr ON tr.id = ta.revision_id
        JOIN page_lines AS pl ON pl.id = tr.page_line_id
        JOIN displayable_manuscript_pages AS dp ON dp.id = pl.page_id
        WHERE ta.revision_id = %s AND tr.review_status = 'reviewed'
        ORDER BY ta.start_offset, ta.id
        LIMIT %s OFFSET %s
        """,
        (revision_id, limit, offset),
    )


@app.get("/api/v1/bibliography", tags=["scholarly metadata"])
def list_open_bibliography(
    limit: int = Query(default=50, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
) -> list[dict[str, Any]]:
    """List bibliographic records whose associated publication license is verified for display."""
    return _fetch_all(
        """
        SELECT rb.id, rb.citation_key, rb.title, rb.creators, rb.publisher,
               rb.publication_date, rb.doi, rb.source_uri, rb.resource_type,
               rb.language_codes, rb.notes, l.name AS license_name,
               l.license_uri, l.attribution_required
        FROM research_bibliography AS rb
        JOIN licenses AS l ON l.id = rb.license_id
        WHERE l.review_status = 'verified' AND l.allows_display = TRUE
        ORDER BY rb.publication_date DESC NULLS LAST, rb.title, rb.id
        LIMIT %s OFFSET %s
        """,
        (limit, offset),
    )


# Authentication routes are isolated from the public, license-filtered read API.
from app.auth import router as auth_router  # noqa: E402

app.include_router(auth_router)
