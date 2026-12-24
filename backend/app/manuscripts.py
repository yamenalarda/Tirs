"""Authenticated manuscript catalog, page upload, and publication workflow."""
from __future__ import annotations

import hashlib
from pathlib import Path
from typing import Any

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile
from fastapi.responses import Response
from pydantic import BaseModel, Field, HttpUrl

from app.auth import _audit, _connect, require_roles
from app.storage import get_storage_backend
from app.storage_quota import check_upload_capacity, record_storage_snapshot, reserve_egress

router = APIRouter(prefix="/api/v1", tags=["manuscript research"])
RESEARCH_ROLES = ("researcher", "expert", "admin")
MAX_IMAGE_BYTES = 25 * 1024 * 1024

IMAGE_SIGNATURES = (
    (lambda b: b.startswith(b"\xff\xd8\xff"), "image/jpeg", ".jpg"),
    (lambda b: b.startswith(b"\x89PNG\r\n\x1a\n"), "image/png", ".png"),
    (lambda b: b.startswith((b"II*\x00", b"MM\x00*")), "image/tiff", ".tif"),
    (lambda b: len(b) >= 12 and b[:4] == b"RIFF" and b[8:12] == b"WEBP",
     "image/webp", ".webp"),
)


class InstitutionInput(BaseModel):
    name: str = Field(min_length=2, max_length=300)
    country_code: str | None = Field(default=None, pattern="^[A-Za-z]{2}$")
    website_uri: HttpUrl | None = None
    notes: str | None = Field(default=None, max_length=4000)


class RepositoryInput(BaseModel):
    institution_id: int = Field(gt=0)
    name: str = Field(min_length=2, max_length=300)
    repository_code: str | None = Field(default=None, max_length=100)
    website_uri: HttpUrl | None = None
    notes: str | None = Field(default=None, max_length=4000)


class CollectionInput(BaseModel):
    repository_id: int = Field(gt=0)
    name: str = Field(min_length=2, max_length=300)
    collection_code: str | None = Field(default=None, max_length=100)
    description: str | None = Field(default=None, max_length=4000)


class ManuscriptInput(BaseModel):
    collection_id: int = Field(gt=0)
    shelfmark: str = Field(min_length=1, max_length=150)
    title: str = Field(min_length=1, max_length=500)
    alternate_titles: list[str] = Field(default_factory=list, max_length=30)
    language_codes: list[str] = Field(default_factory=list, max_length=20)
    script_codes: list[str] = Field(default_factory=list, max_length=20)
    dialect_codes: list[str] = Field(default_factory=list, max_length=20)
    date_display: str | None = Field(default=None, max_length=120)
    date_not_before: int | None = Field(default=None, ge=1, le=3000)
    date_not_after: int | None = Field(default=None, ge=1, le=3000)
    origin_place: str | None = Field(default=None, max_length=300)
    material: str | None = Field(default=None, max_length=100)
    extent_description: str | None = Field(default=None, max_length=500)
    catalogue_uri: HttpUrl | None = None
    description: str | None = Field(default=None, max_length=8000)


def _dict(row: Any) -> dict[str, Any]:
    return dict(row)


@router.post("/research/institutions", status_code=201)
def create_institution(payload: InstitutionInput,
                       user: dict[str, Any] = Depends(require_roles(*RESEARCH_ROLES))):
    with _connect() as connection:
        with connection.cursor() as cursor:
            row = cursor.execute(
                """INSERT INTO archival_institutions
                   (name, country_code, website_uri, notes, created_by)
                   VALUES (%s, %s, %s, %s, %s)
                   RETURNING id, name, country_code, website_uri, created_at""",
                (payload.name.strip(), payload.country_code.upper() if payload.country_code else None,
                 str(payload.website_uri) if payload.website_uri else None,
                 payload.notes, user["id"]),
            ).fetchone()
            _audit(cursor, user["id"], "manuscript.institution_created", None,
                   {"institution_id": row["id"]})
    return _dict(row)


@router.post("/research/repositories", status_code=201)
def create_repository(payload: RepositoryInput,
                      user: dict[str, Any] = Depends(require_roles(*RESEARCH_ROLES))):
    with _connect() as connection:
        with connection.cursor() as cursor:
            exists = cursor.execute(
                "SELECT 1 FROM archival_institutions WHERE id = %s",
                (payload.institution_id,),
            ).fetchone()
            if not exists:
                raise HTTPException(status_code=404, detail="Institution not found")
            row = cursor.execute(
                """INSERT INTO archival_repositories
                   (institution_id, name, repository_code, website_uri, notes, created_by)
                   VALUES (%s, %s, %s, %s, %s, %s)
                   RETURNING id, institution_id, name, repository_code, website_uri""",
                (payload.institution_id, payload.name.strip(), payload.repository_code,
                 str(payload.website_uri) if payload.website_uri else None,
                 payload.notes, user["id"]),
            ).fetchone()
            _audit(cursor, user["id"], "manuscript.repository_created", None,
                   {"repository_id": row["id"], "institution_id": payload.institution_id})
    return _dict(row)


@router.post("/research/collections", status_code=201)
def create_collection(payload: CollectionInput,
                      user: dict[str, Any] = Depends(require_roles(*RESEARCH_ROLES))):
    with _connect() as connection:
        with connection.cursor() as cursor:
            exists = cursor.execute(
                "SELECT 1 FROM archival_repositories WHERE id = %s",
                (payload.repository_id,),
            ).fetchone()
            if not exists:
                raise HTTPException(status_code=404, detail="Repository not found")
            row = cursor.execute(
                """INSERT INTO archival_collections
                   (repository_id, name, collection_code, description, created_by)
                   VALUES (%s, %s, %s, %s, %s)
                   RETURNING id, repository_id, name, collection_code, description""",
                (payload.repository_id, payload.name.strip(), payload.collection_code,
                 payload.description, user["id"]),
            ).fetchone()
            _audit(cursor, user["id"], "manuscript.collection_created", None,
                   {"collection_id": row["id"], "repository_id": payload.repository_id})
    return _dict(row)


@router.post("/research/manuscripts", status_code=201)
def create_manuscript(payload: ManuscriptInput,
                      user: dict[str, Any] = Depends(require_roles(*RESEARCH_ROLES))):
    if (payload.date_not_before is not None and payload.date_not_after is not None
            and payload.date_not_before > payload.date_not_after):
        raise HTTPException(status_code=422, detail="Date range is reversed")
    with _connect() as connection:
        with connection.cursor() as cursor:
            collection = cursor.execute(
                "SELECT id FROM archival_collections WHERE id = %s",
                (payload.collection_id,),
            ).fetchone()
            if collection is None:
                raise HTTPException(status_code=404, detail="Collection not found")
            row = cursor.execute(
                """INSERT INTO manuscripts
                   (collection_id, shelfmark, title, alternate_titles, language_codes,
                    script_codes, dialect_codes, date_display, date_not_before,
                    date_not_after, origin_place, material, extent_description,
                    catalogue_uri, description, created_by, updated_by)
                   VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
                   RETURNING id, collection_id, shelfmark, title, language_codes,
                             script_codes, dialect_codes, date_display,
                             date_not_before, date_not_after, record_status, created_at""",
                (payload.collection_id, payload.shelfmark.strip(), payload.title.strip(),
                 payload.alternate_titles, payload.language_codes, payload.script_codes,
                 payload.dialect_codes, payload.date_display, payload.date_not_before,
                 payload.date_not_after, payload.origin_place, payload.material,
                 payload.extent_description,
                 str(payload.catalogue_uri) if payload.catalogue_uri else None,
                 payload.description, user["id"], user["id"]),
            ).fetchone()
            _audit(cursor, user["id"], "manuscript.record_created", None,
                   {"manuscript_id": row["id"], "collection_id": payload.collection_id,
                    "record_status": "draft"})
    return _dict(row)


@router.get("/research/manuscripts")
def list_research_manuscripts(
    user: dict[str, Any] = Depends(require_roles(*RESEARCH_ROLES)),
):
    with _connect() as connection:
        if user["role"] == "researcher":
            rows = connection.execute(
                """SELECT m.id, m.shelfmark, m.title, m.date_display, m.record_status,
                          COUNT(p.id)::int AS page_count, c.name AS collection_name, r.name AS repository_name,
                          i.name AS institution_name
                   FROM manuscripts m
                   JOIN archival_collections c ON c.id = m.collection_id
                   JOIN archival_repositories r ON r.id = c.repository_id
                   JOIN archival_institutions i ON i.id = r.institution_id
                   LEFT JOIN manuscript_pages p ON p.manuscript_id = m.id
                   WHERE m.created_by = %s OR m.record_status = 'published'
                   GROUP BY m.id, c.name, r.name, i.name
                   ORDER BY m.updated_at DESC, m.id DESC""",
                (user["id"],),
            ).fetchall()
        else:
            rows = connection.execute(
                """SELECT m.id, m.shelfmark, m.title, m.date_display, m.record_status,
                          COUNT(p.id)::int AS page_count, c.name AS collection_name, r.name AS repository_name,
                          i.name AS institution_name
                   FROM manuscripts m
                   JOIN archival_collections c ON c.id = m.collection_id
                   JOIN archival_repositories r ON r.id = c.repository_id
                   JOIN archival_institutions i ON i.id = r.institution_id
                   LEFT JOIN manuscript_pages p ON p.manuscript_id = m.id
                   GROUP BY m.id, c.name, r.name, i.name
                   ORDER BY m.updated_at DESC, m.id DESC"""
            ).fetchall()
    return [_dict(row) for row in rows]


@router.get("/research/manuscripts/{manuscript_id}")
def get_research_manuscript(
    manuscript_id: int,
    user: dict[str, Any] = Depends(require_roles(*RESEARCH_ROLES)),
):
    with _connect() as connection:
        row = connection.execute(
            """SELECT m.*, c.name AS collection_name, r.name AS repository_name,
                      i.name AS institution_name
               FROM manuscripts m
               JOIN archival_collections c ON c.id = m.collection_id
               JOIN archival_repositories r ON r.id = c.repository_id
               JOIN archival_institutions i ON i.id = r.institution_id
               WHERE m.id = %s
                 AND (m.record_status = 'published' OR m.created_by = %s OR %s IN ('expert','admin'))""",
            (manuscript_id, user["id"], user["role"]),
        ).fetchone()
        if row is None:
            raise HTTPException(status_code=404, detail="Manuscript not found")
        pages = connection.execute(
            """SELECT p.id, p.page_label, p.folio_label, p.folio_side, p.sequence_number,
                      p.media_type, p.width_px, p.height_px, p.license_id,
                      p.storage_backend, p.record_status,
                      l.review_status AS license_review_status,
                      l.allows_display, l.allows_download
               FROM manuscript_pages p
               JOIN licenses l ON l.id = p.license_id
               WHERE p.manuscript_id = %s
               ORDER BY p.sequence_number NULLS LAST, p.id""",
            (manuscript_id,),
        ).fetchall()
    result = _dict(row)
    result["pages"] = [_dict(page) for page in pages]
    return result


@router.post("/research/manuscripts/{manuscript_id}/pages", status_code=201)
async def upload_manuscript_page(
    manuscript_id: int,
    page_label: str = Form(min_length=1, max_length=120),
    license_id: int = Form(gt=0),
    folio_label: str | None = Form(default=None, max_length=120),
    folio_side: str = Form(default="unknown", pattern="^(recto|verso|single|unknown)$"),
    sequence_number: int | None = Form(default=None, gt=0),
    file: UploadFile = File(...),
    user: dict[str, Any] = Depends(require_roles(*RESEARCH_ROLES)),
):
    content = await file.read(MAX_IMAGE_BYTES + 1)
    if not content or len(content) > MAX_IMAGE_BYTES:
        raise HTTPException(status_code=413, detail="Image must be between 1 byte and 25 MiB")
    signature = next((item for item in IMAGE_SIGNATURES if item[0](content)), None)
    if signature is None:
        raise HTTPException(status_code=415, detail="Unsupported or invalid image format")
    _, media_type, suffix = signature
    original_filename = Path(file.filename or "manuscript-image").name[:255]
    storage = get_storage_backend()
    object_key = None
    try:
        with _connect() as connection:
            with connection.cursor() as cursor:
                manuscript = cursor.execute(
                    """SELECT m.id, m.shelfmark, m.title, c.name AS collection_name,
                              r.name AS repository_name, i.name AS institution_name,
                              m.record_status, m.created_by
                       FROM manuscripts m
                       JOIN archival_collections c ON c.id = m.collection_id
                       JOIN archival_repositories r ON r.id = c.repository_id
                       JOIN archival_institutions i ON i.id = r.institution_id
                       WHERE m.id = %s FOR UPDATE OF m""",
                    (manuscript_id,),
                ).fetchone()
                if manuscript is None or (
                    user["role"] == "researcher" and manuscript["created_by"] != user["id"]
                ):
                    raise HTTPException(status_code=404, detail="Manuscript not found")
                if manuscript["record_status"] != "draft":
                    raise HTTPException(status_code=409, detail="Only draft manuscripts accept new pages")
                license_row = cursor.execute(
                    "SELECT id FROM licenses WHERE id = %s", (license_id,)
                ).fetchone()
                if license_row is None:
                    raise HTTPException(status_code=422, detail="License record does not exist")
                if storage.backend_name == "b2":
                    check_upload_capacity(cursor, len(content))
                try:
                    object_key = storage.put(content, suffix)
                except (OSError, ValueError, RuntimeError) as exc:
                    raise HTTPException(status_code=503, detail="Image storage is unavailable") from exc
                source = cursor.execute(
                    """INSERT INTO archival_sources
                       (institution, collection_name, shelfmark, title, notes)
                       VALUES (%s, %s, %s, %s, %s)
                       RETURNING id""",
                    (manuscript["institution_name"], manuscript["collection_name"],
                     manuscript["shelfmark"], manuscript["title"],
                     "Linked to structured manuscript record; image rights are governed by page license."),
                ).fetchone()
                page = cursor.execute(
                    """INSERT INTO manuscript_pages
                       (source_id, manuscript_id, page_label, folio_label, folio_side,
                        sequence_number, image_object_key, image_sha256, media_type,
                        image_bytes, original_filename, uploaded_by, storage_backend,
                        license_id, record_status)
                       VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, 'draft')
                       RETURNING id, manuscript_id, page_label, folio_label, folio_side,
                                 sequence_number, media_type, image_bytes, license_id, record_status""",
                    (source["id"], manuscript_id, page_label.strip(), folio_label,
                     folio_side, sequence_number, object_key,
                     hashlib.sha256(content).hexdigest(), media_type, len(content),
                     original_filename, user["id"], storage.backend_name, license_id),
                ).fetchone()
                if storage.backend_name == "b2":
                    record_storage_snapshot(cursor)
                cursor.execute(
                    "UPDATE manuscripts SET updated_by = %s, updated_at = NOW() WHERE id = %s",
                    (user["id"], manuscript_id),
                )
                _audit(cursor, user["id"], "manuscript.page_uploaded", None,
                       {"manuscript_id": manuscript_id, "page_id": page["id"],
                        "license_id": license_id, "bytes": len(content),
                        "sha256": hashlib.sha256(content).hexdigest()})
        return _dict(page)
    except Exception:
        if object_key is not None:
            try:
                storage.delete(object_key)
            except (OSError, ValueError, RuntimeError):
                pass
        raise


@router.post("/expert/manuscripts/{manuscript_id}/publish")
def publish_manuscript(
    manuscript_id: int,
    user: dict[str, Any] = Depends(require_roles("expert", "admin")),
):
    with _connect() as connection:
        with connection.cursor() as cursor:
            manuscript = cursor.execute(
                "SELECT id, record_status FROM manuscripts WHERE id = %s FOR UPDATE",
                (manuscript_id,),
            ).fetchone()
            if manuscript is None:
                raise HTTPException(status_code=404, detail="Manuscript not found")
            if manuscript["record_status"] != "draft":
                raise HTTPException(status_code=409, detail="Only draft manuscripts can be published")
            pages = cursor.execute(
                """SELECT p.id, l.review_status, l.allows_display
                   FROM manuscript_pages p
                   JOIN licenses l ON l.id = p.license_id
                   WHERE p.manuscript_id = %s
                   FOR UPDATE OF p, l""",
                (manuscript_id,),
            ).fetchall()
            if not pages:
                raise HTTPException(status_code=422, detail="A manuscript needs at least one page")
            if any(p["review_status"] != "verified" or not p["allows_display"] for p in pages):
                raise HTTPException(status_code=403, detail="Every page needs verified display permission")
            cursor.execute(
                "UPDATE manuscript_pages SET record_status = 'published' WHERE manuscript_id = %s",
                (manuscript_id,),
            )
            cursor.execute(
                """UPDATE manuscripts SET record_status = 'published',
                   updated_by = %s, updated_at = NOW() WHERE id = %s""",
                (user["id"], manuscript_id),
            )
            _audit(cursor, user["id"], "manuscript.published", None,
                   {"manuscript_id": manuscript_id, "page_count": len(pages)})
    return {"id": manuscript_id, "record_status": "published", "page_count": len(pages)}


@router.get("/manuscript-pages/{page_id}/image")
def get_manuscript_page_image(page_id: int):
    with _connect() as connection:
        page = connection.execute(
            """SELECT id, image_object_key, storage_backend, media_type, image_bytes
               FROM displayable_manuscript_pages WHERE id = %s""",
            (page_id,),
        ).fetchone()
        if page is not None and page["storage_backend"] == "b2":
            reserve_egress(connection, int(page["image_bytes"]))
    if page is None:
        raise HTTPException(status_code=404, detail="Manuscript image not found")
    try:
        content = get_storage_backend(page["storage_backend"]).read(page["image_object_key"])
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail="Manuscript image not found") from exc
    except (OSError, ValueError, RuntimeError) as exc:
        raise HTTPException(status_code=503, detail="Manuscript image storage is unavailable") from exc
    return Response(content, media_type=page["media_type"],
                    headers={"Cache-Control": "private, no-store"})


@router.get("/manuscript-pages/{page_id}/download")
def download_manuscript_page_image(page_id: int):
    """Serve an attachment only when verified rights explicitly permit downloads."""
    with _connect() as connection:
        page = connection.execute(
            """SELECT p.id, p.image_object_key, p.storage_backend, p.media_type,
                      p.image_bytes, l.allows_download
               FROM manuscript_pages p
               JOIN licenses l ON l.id = p.license_id
               WHERE p.id = %s AND p.record_status = 'published'
                 AND l.review_status = 'verified' AND l.allows_download = TRUE""",
            (page_id,),
        ).fetchone()
        if page is not None and page["storage_backend"] == "b2":
            reserve_egress(connection.cursor(), int(page["image_bytes"]))
    if page is None:
        raise HTTPException(status_code=404, detail="Download is not permitted for this manuscript page")
    try:
        content = get_storage_backend(page["storage_backend"]).read(page["image_object_key"])
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail="Manuscript image not found") from exc
    except (OSError, ValueError, RuntimeError) as exc:
        raise HTTPException(status_code=503, detail="Manuscript image storage is unavailable") from exc
    suffix = {"image/jpeg": ".jpg", "image/png": ".png", "image/tiff": ".tif",
              "image/webp": ".webp"}.get(page["media_type"], ".bin")
    return Response(content, media_type=page["media_type"],
                    headers={"Content-Disposition": f'attachment; filename="tirs-manuscript-page-{page_id}{suffix}"',
                             "Cache-Control": "private, no-store"})


@router.get("/research/institutions")
def list_institutions(user: dict[str, Any] = Depends(require_roles(*RESEARCH_ROLES))):
    with _connect() as connection:
        rows = connection.execute(
            "SELECT id, name, country_code, website_uri FROM archival_institutions ORDER BY name, id"
        ).fetchall()
    return [_dict(row) for row in rows]


@router.get("/research/repositories")
def list_repositories(user: dict[str, Any] = Depends(require_roles(*RESEARCH_ROLES))):
    with _connect() as connection:
        rows = connection.execute(
            """SELECT r.id, r.institution_id, r.name, r.repository_code,
                      i.name AS institution_name
               FROM archival_repositories r
               JOIN archival_institutions i ON i.id = r.institution_id
               ORDER BY i.name, r.name, r.id"""
        ).fetchall()
    return [_dict(row) for row in rows]


@router.get("/research/collections")
def list_collections(user: dict[str, Any] = Depends(require_roles(*RESEARCH_ROLES))):
    with _connect() as connection:
        rows = connection.execute(
            """SELECT c.id, c.repository_id, c.name, c.collection_code,
                      r.name AS repository_name, i.name AS institution_name
               FROM archival_collections c
               JOIN archival_repositories r ON r.id = c.repository_id
               JOIN archival_institutions i ON i.id = r.institution_id
               ORDER BY i.name, r.name, c.name, c.id"""
        ).fetchall()
    return [_dict(row) for row in rows]


from pydantic import field_validator
import json


class LineGeometryInput(BaseModel):
    line_number: int = Field(gt=0)
    baseline: list[tuple[float, float]] = Field(min_length=2, max_length=1000)
    polygon: list[tuple[float, float]] = Field(min_length=3, max_length=1000)

    @field_validator("baseline", "polygon")
    @classmethod
    def coordinates_must_be_nonnegative(cls, points):
        if any(x < 0 or y < 0 for x, y in points):
            raise ValueError("Line geometry coordinates must be non-negative")
        return points


class LineReviewInput(BaseModel):
    decision: str = Field(pattern="^(approve|reject)$")


class ResearchNoteInput(BaseModel):
    note_type: str = Field(default="research", pattern="^(research|codicology|palaeography|rights|question)$")
    body: str = Field(min_length=1, max_length=12000)


@router.post("/research/pages/{page_id}/lines", status_code=201)
def create_page_line(
    page_id: int,
    payload: LineGeometryInput,
    user: dict[str, Any] = Depends(require_roles(*RESEARCH_ROLES)),
):
    with _connect() as connection:
        with connection.cursor() as cursor:
            page = cursor.execute(
                """SELECT p.id, p.manuscript_id, m.created_by
                   FROM displayable_manuscript_pages p
                   JOIN manuscripts m ON m.id = p.manuscript_id
                   WHERE p.id = %s""",
                (page_id,),
            ).fetchone()
            if page is None or (
                user["role"] == "researcher" and page["created_by"] != user["id"]
            ):
                raise HTTPException(status_code=404, detail="Displayable manuscript page not found")
            row = cursor.execute(
                """INSERT INTO page_lines
                   (page_id, line_number, baseline, polygon, submitted_by, review_status)
                   VALUES (%s, %s, %s::jsonb, %s::jsonb, %s, 'draft')
                   RETURNING id, page_id, line_number, baseline, polygon, review_status, created_at""",
                (page_id, payload.line_number, json.dumps(payload.baseline),
                 json.dumps(payload.polygon), user["id"]),
            ).fetchone()
            _audit(cursor, user["id"], "manuscript.line_geometry_submitted", None,
                   {"page_id": page_id, "line_id": row["id"], "review_status": "draft"})
    return _dict(row)


@router.put("/research/pages/{page_id}/lines/{line_id}")
def update_page_line(
    page_id: int,
    line_id: int,
    payload: LineGeometryInput,
    user: dict[str, Any] = Depends(require_roles(*RESEARCH_ROLES)),
):
    with _connect() as connection:
        with connection.cursor() as cursor:
            row = cursor.execute(
                """UPDATE page_lines pl
                   SET line_number = %s, baseline = %s::jsonb, polygon = %s::jsonb,
                       review_status = 'draft', reviewed_by = NULL, reviewed_at = NULL
                   FROM displayable_manuscript_pages p
                   JOIN manuscripts m ON m.id = p.manuscript_id
                   WHERE pl.id = %s AND pl.page_id = %s AND p.id = pl.page_id
                     AND p.record_status = 'published'
                     AND (pl.review_status IN ('draft', 'rejected'))
                     AND (pl.submitted_by = %s OR %s IN ('expert', 'admin'))
                     AND (m.created_by = %s OR %s IN ('expert', 'admin'))
                   RETURNING pl.id, pl.page_id, pl.line_number, pl.baseline,
                             pl.polygon, pl.review_status, pl.submitted_by""",
                (payload.line_number, json.dumps(payload.baseline),
                 json.dumps(payload.polygon), line_id, page_id, user["id"],
                 user["role"], user["id"], user["role"]),
            ).fetchone()
            if row is None:
                raise HTTPException(status_code=404, detail="Editable draft line geometry not found")
            _audit(cursor, user["id"], "manuscript.line_geometry_updated", None,
                   {"page_id": page_id, "line_id": line_id,
                    "review_status": "draft"})
    return _dict(row)


@router.post("/expert/pages/{page_id}/lines/{line_id}/review")
def review_page_line(
    page_id: int,
    line_id: int,
    payload: LineReviewInput,
    user: dict[str, Any] = Depends(require_roles("expert", "admin")),
):
    status = "reviewed" if payload.decision == "approve" else "rejected"
    with _connect() as connection:
        with connection.cursor() as cursor:
            row = cursor.execute(
                """UPDATE page_lines
                   SET review_status = %s, reviewed_by = %s, reviewed_at = NOW()
                   WHERE id = %s AND page_id = %s AND review_status = 'draft'
                     AND submitted_by IS DISTINCT FROM %s
                   RETURNING id, page_id, line_number, review_status, reviewed_by, reviewed_at""",
                (status, user["id"], line_id, page_id, user["id"]),
            ).fetchone()
            if row is None:
                raise HTTPException(status_code=404, detail="Pending line geometry not found")
            _audit(cursor, user["id"], "manuscript.line_geometry_reviewed", None,
                   {"page_id": page_id, "line_id": line_id, "decision": payload.decision})
    return _dict(row)


@router.post("/research/manuscripts/{manuscript_id}/notes", status_code=201)
def create_research_note(
    manuscript_id: int,
    payload: ResearchNoteInput,
    user: dict[str, Any] = Depends(require_roles(*RESEARCH_ROLES)),
):
    with _connect() as connection:
        with connection.cursor() as cursor:
            manuscript = cursor.execute(
                """SELECT id, created_by FROM manuscripts WHERE id = %s
                   AND (created_by = %s OR %s IN ('expert', 'admin') OR record_status = 'published')""",
                (manuscript_id, user["id"], user["role"]),
            ).fetchone()
            if manuscript is None:
                raise HTTPException(status_code=404, detail="Manuscript not found")
            row = cursor.execute(
                """INSERT INTO manuscript_research_notes
                   (manuscript_id, user_id, note_type, body)
                   VALUES (%s, %s, %s, %s)
                   RETURNING id, manuscript_id, user_id, note_type, body, visibility, created_at""",
                (manuscript_id, user["id"], payload.note_type, payload.body.strip()),
            ).fetchone()
            _audit(cursor, user["id"], "manuscript.research_note_created", None,
                   {"manuscript_id": manuscript_id, "note_id": row["id"],
                    "note_type": payload.note_type})
    return _dict(row)


@router.get("/research/manuscripts/{manuscript_id}/notes")
def list_research_notes(
    manuscript_id: int,
    user: dict[str, Any] = Depends(require_roles(*RESEARCH_ROLES)),
):
    with _connect() as connection:
        manuscript = connection.execute(
            """SELECT id FROM manuscripts WHERE id = %s
               AND (created_by = %s OR %s IN ('expert', 'admin') OR record_status = 'published')""",
            (manuscript_id, user["id"], user["role"]),
        ).fetchone()
        if manuscript is None:
            raise HTTPException(status_code=404, detail="Manuscript not found")
        rows = connection.execute(
            """SELECT id, manuscript_id, page_id, user_id, note_type, body, created_at
               FROM manuscript_research_notes
               WHERE manuscript_id = %s AND user_id = %s
               ORDER BY created_at DESC, id DESC""",
            (manuscript_id, user["id"]),
        ).fetchall()
    return [_dict(row) for row in rows]


@router.get("/research/pages/{page_id}/lines")
def list_research_page_lines(
    page_id: int,
    user: dict[str, Any] = Depends(require_roles(*RESEARCH_ROLES)),
):
    with _connect() as connection:
        page = connection.execute(
            """SELECT p.id, m.created_by FROM displayable_manuscript_pages p
               JOIN manuscripts m ON m.id = p.manuscript_id WHERE p.id = %s""",
            (page_id,),
        ).fetchone()
        if page is None or (
            user["role"] == "researcher" and page["created_by"] != user["id"]
        ):
            raise HTTPException(status_code=404, detail="Displayable manuscript page not found")
        if user["role"] == "researcher":
            rows = connection.execute(
                """SELECT id, page_id, line_number, baseline, polygon,
                          review_status, submitted_by, reviewed_by, reviewed_at
                   FROM page_lines WHERE page_id = %s
                     AND (submitted_by = %s OR review_status IN ('legacy', 'reviewed'))
                   ORDER BY line_number, id""",
                (page_id, user["id"]),
            ).fetchall()
        else:
            rows = connection.execute(
                """SELECT id, page_id, line_number, baseline, polygon,
                          review_status, submitted_by, reviewed_by, reviewed_at
                   FROM page_lines WHERE page_id = %s ORDER BY line_number, id""",
                (page_id,),
            ).fetchall()
    return [_dict(row) for row in rows]


@router.get("/expert/manuscripts/{manuscript_id}/pending-lines")
def list_pending_manuscript_lines(
    manuscript_id: int,
    user: dict[str, Any] = Depends(require_roles("expert", "admin")),
):
    with _connect() as connection:
        rows = connection.execute(
            """SELECT pl.id, pl.page_id, pl.line_number, pl.baseline, pl.polygon,
                      pl.submitted_by, pl.created_at, p.page_label, m.shelfmark
               FROM page_lines pl
               JOIN manuscript_pages p ON p.id = pl.page_id
               JOIN manuscripts m ON m.id = p.manuscript_id
               WHERE m.id = %s AND pl.review_status = 'draft'
               ORDER BY p.sequence_number NULLS LAST, p.id, pl.line_number, pl.id""",
            (manuscript_id,),
        ).fetchall()
    return [_dict(row) for row in rows]
