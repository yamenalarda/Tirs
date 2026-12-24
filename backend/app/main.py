"""Read-only scholarly metadata API for Tirs.

Writes and review actions are intentionally withheld until authentication,
authorization, and expert-review workflows are implemented.
"""
from __future__ import annotations

import os
from typing import Any

import psycopg
from fastapi import FastAPI, HTTPException, Query
from psycopg.rows import dict_row

app = FastAPI(
    title="Tirs API",
    description="Read-only API for license-aware scholarly metadata.",
    version="0.2.0",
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
