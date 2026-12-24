"""Versioned manuscript transcription drafts, reading annotations, and expert review."""
from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field

from app.auth import _audit, _connect, require_roles

router = APIRouter(prefix="/api/v1", tags=["manuscript transcription"])
RESEARCH_ROLES = ("researcher", "expert", "admin")


class TranscriptionInput(BaseModel):
    text_syriac: str = Field(min_length=1, max_length=20000)
    transliteration_ar: str | None = Field(default=None, max_length=20000)
    transliteration_latn: str | None = Field(default=None, max_length=20000)
    transcription_license_id: int | None = Field(default=None, gt=0)


class AnnotationInput(BaseModel):
    start_offset: int = Field(ge=0)
    end_offset: int = Field(gt=0)
    segment_text: str = Field(min_length=1, max_length=500)
    reading_status: str = Field(pattern="^(clear|uncertain|restored)$")
    note: str | None = Field(default=None, max_length=2000)


class ReviewInput(BaseModel):
    decision: str = Field(pattern="^(approve|reject)$")
    note: str | None = Field(default=None, max_length=2000)


def _row(row: Any) -> dict[str, Any]:
    return dict(row)


@router.post("/research/lines/{line_id}/transcriptions", status_code=201)
def create_transcription(
    line_id: int,
    payload: TranscriptionInput,
    user: dict[str, Any] = Depends(require_roles(*RESEARCH_ROLES)),
):
    with _connect() as connection:
        with connection.cursor() as cursor:
            line = cursor.execute(
                """SELECT pl.id, m.created_by, p.record_status
                   FROM page_lines pl
                   JOIN displayable_manuscript_pages p ON p.id = pl.page_id
                   JOIN manuscripts m ON m.id = p.manuscript_id
                   WHERE pl.id = %s AND pl.review_status IN ('legacy', 'reviewed')""",
                (line_id,),
            ).fetchone()
            if line is None or (
                user["role"] == "researcher" and line["created_by"] != user["id"]
            ):
                raise HTTPException(status_code=404, detail="Displayable manuscript line not found")
            revision_number = cursor.execute(
                "SELECT COALESCE(MAX(revision_number), 0) + 1 AS next FROM transcription_revisions WHERE page_line_id = %s",
                (line_id,),
            ).fetchone()["next"]
            if payload.transcription_license_id is not None:
                license_row = cursor.execute(
                    "SELECT id FROM licenses WHERE id = %s",
                    (payload.transcription_license_id,),
                ).fetchone()
                if license_row is None:
                    raise HTTPException(status_code=422, detail="Transcription license not found")
            revision = cursor.execute(
                """INSERT INTO transcription_revisions
                   (page_line_id, revision_number, text_syriac, transliteration_ar,
                    transliteration_latn, transcription_license_id,
                    origin, review_status, created_by)
                   VALUES (%s, %s, %s, %s, %s, %s, 'human', 'draft', %s)
                   RETURNING id, page_line_id, revision_number, text_syriac,
                             transliteration_ar, transliteration_latn,
                             transcription_license_id, origin, review_status, created_at""",
                (line_id, revision_number, payload.text_syriac.strip(),
                 payload.transliteration_ar, payload.transliteration_latn,
                 payload.transcription_license_id, str(user["id"])),
            ).fetchone()
            _audit(cursor, user["id"], "manuscript.transcription_submitted", None,
                   {"line_id": line_id, "revision_id": revision["id"],
                    "revision_number": revision_number, "review_status": "draft"})
    return _row(revision)


@router.get("/research/lines/{line_id}/transcriptions")
def list_research_transcriptions(
    line_id: int,
    user: dict[str, Any] = Depends(require_roles(*RESEARCH_ROLES)),
):
    with _connect() as connection:
        line = connection.execute(
            """SELECT pl.id, m.created_by
               FROM page_lines pl
               JOIN manuscript_pages p ON p.id = pl.page_id
               JOIN manuscripts m ON m.id = p.manuscript_id
               WHERE pl.id = %s
                 AND (p.record_status = 'published' OR m.created_by = %s OR %s IN ('expert','admin'))""",
            (line_id, user["id"], user["role"]),
        ).fetchone()
        if line is None:
            raise HTTPException(status_code=404, detail="Manuscript line not found")
        rows = connection.execute(
            """SELECT id, page_line_id, revision_number, text_syriac,
                      transliteration_ar, transliteration_latn, origin,
                      review_status, reviewed_by, reviewed_at, created_at,
                      htr_model_id, htr_confidence, htr_raw_confidences,
                      htr_cuts, htr_confidence_method
               FROM transcription_revisions
               WHERE page_line_id = %s
                 AND (review_status = 'reviewed' OR created_by = %s OR %s IN ('expert','admin'))
               ORDER BY revision_number DESC, id DESC""",
            (line_id, str(user["id"]), user["role"]),
        ).fetchall()
    return [_row(item) for item in rows]


@router.post("/research/transcriptions/{revision_id}/annotations", status_code=201)
def create_transcription_annotation(
    revision_id: int,
    payload: AnnotationInput,
    user: dict[str, Any] = Depends(require_roles(*RESEARCH_ROLES)),
):
    if payload.end_offset <= payload.start_offset:
        raise HTTPException(status_code=422, detail="Annotation end must be after its start")
    with _connect() as connection:
        with connection.cursor() as cursor:
            revision = cursor.execute(
                """SELECT tr.id, tr.text_syriac, tr.created_by, tr.review_status,
                          m.created_by AS manuscript_owner
                   FROM transcription_revisions tr
                   JOIN page_lines pl ON pl.id = tr.page_line_id
                   JOIN manuscript_pages p ON p.id = pl.page_id
                   JOIN manuscripts m ON m.id = p.manuscript_id
                   WHERE tr.id = %s""",
                (revision_id,),
            ).fetchone()
            if revision is None or (
                user["role"] == "researcher" and revision["manuscript_owner"] != user["id"]
            ):
                raise HTTPException(status_code=404, detail="Transcription revision not found")
            if revision["review_status"] == "reviewed":
                raise HTTPException(status_code=409, detail="Reviewed revisions are immutable")
            if revision["created_by"] != str(user["id"]) and user["role"] == "researcher":
                raise HTTPException(status_code=403, detail="Only the author may annotate this draft")
            if payload.end_offset > len(revision["text_syriac"]):
                raise HTTPException(status_code=422, detail="Annotation offset exceeds transcription length")
            expected = revision["text_syriac"][payload.start_offset:payload.end_offset]
            if expected != payload.segment_text:
                raise HTTPException(status_code=422, detail="Segment text does not match the selected offsets")
            annotation = cursor.execute(
                """INSERT INTO transcription_annotations
                   (revision_id, start_offset, end_offset, segment_text,
                    reading_status, note, created_by)
                   VALUES (%s, %s, %s, %s, %s, %s, %s)
                   RETURNING id, revision_id, start_offset, end_offset,
                             segment_text, reading_status, note, created_at""",
                (revision_id, payload.start_offset, payload.end_offset,
                 payload.segment_text, payload.reading_status, payload.note, user["id"]),
            ).fetchone()
            _audit(cursor, user["id"], "manuscript.reading_annotation_created", None,
                   {"revision_id": revision_id, "annotation_id": annotation["id"],
                    "reading_status": payload.reading_status})
    return _row(annotation)


@router.get("/research/transcriptions/{revision_id}/annotations")
def list_research_annotations(
    revision_id: int,
    user: dict[str, Any] = Depends(require_roles(*RESEARCH_ROLES)),
):
    with _connect() as connection:
        revision = connection.execute(
            """SELECT tr.id, tr.created_by, m.created_by AS manuscript_owner
               FROM transcription_revisions tr
               JOIN page_lines pl ON pl.id = tr.page_line_id
               JOIN manuscript_pages p ON p.id = pl.page_id
               JOIN manuscripts m ON m.id = p.manuscript_id
               WHERE tr.id = %s
                 AND (m.created_by = %s OR tr.created_by = %s OR %s IN ('expert','admin'))""",
            (revision_id, user["id"], str(user["id"]), user["role"]),
        ).fetchone()
        if revision is None:
            raise HTTPException(status_code=404, detail="Transcription revision not found")
        rows = connection.execute(
            """SELECT id, revision_id, start_offset, end_offset, segment_text,
                      reading_status, note, created_at
               FROM transcription_annotations WHERE revision_id = %s
               ORDER BY start_offset, end_offset, id""",
            (revision_id,),
        ).fetchall()
    return [_row(item) for item in rows]


@router.post("/expert/transcriptions/{revision_id}/review")
def review_transcription(
    revision_id: int,
    payload: ReviewInput,
    user: dict[str, Any] = Depends(require_roles("expert", "admin")),
):
    status = "reviewed" if payload.decision == "approve" else "rejected"
    with _connect() as connection:
        with connection.cursor() as cursor:
            revision = cursor.execute(
                """UPDATE transcription_revisions tr
                   SET review_status = %s,
                       reviewed_by = CASE WHEN %s = 'reviewed' THEN %s ELSE NULL END,
                       reviewed_at = CASE WHEN %s = 'reviewed' THEN NOW() ELSE NULL END
                   FROM page_lines pl
                   WHERE tr.id = %s AND pl.id = tr.page_line_id
                     AND pl.review_status IN ('legacy', 'reviewed')
                     AND tr.review_status IN ('draft', 'unreviewed')
                     AND tr.created_by IS DISTINCT FROM %s
                   RETURNING tr.id, tr.page_line_id, tr.revision_number, tr.review_status,
                             tr.reviewed_by, tr.reviewed_at""",
                (status, status, user["id"], status, revision_id, str(user["id"])),
            ).fetchone()
            if revision is None:
                raise HTTPException(status_code=404, detail="Pending transcription from another contributor not found")
            _audit(cursor, user["id"], "manuscript.transcription_reviewed", None,
                   {"revision_id": revision_id, "decision": payload.decision,
                    "note": payload.note})
    return _row(revision)
