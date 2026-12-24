"""Grounded translation context and expert review API.

This module prepares traceable context; it deliberately does not call a model
or generate translations.
"""
from __future__ import annotations

import hashlib
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field

from app.auth import _audit, _connect, require_roles

router = APIRouter(prefix="/api/v1/expert/translations", tags=["grounded translation"])


def expert_user(user: dict[str, Any] = Depends(require_roles("expert", "admin"))) -> dict[str, Any]:
    return user


class SuggestionReviewInput(BaseModel):
    decision: str = Field(pattern="^(accept|reject)$")
    note: str | None = Field(default=None, max_length=2000)


def _row(row: Any) -> dict[str, Any]:
    return dict(row)


@router.get("/context/{revision_id}")
def get_translation_context(
    revision_id: int,
    user: dict[str, Any] = Depends(expert_user),
) -> dict[str, Any]:
    """Return a reviewed Syriac revision and its explicitly linked scholarly context."""
    with _connect() as connection:
        revision = connection.execute(
            """
            SELECT tr.id, tr.page_line_id, tr.revision_number, tr.text_syriac,
                   tr.transliteration_ar, tr.transliteration_latn, tr.created_at
            FROM transcription_revisions tr
            JOIN page_lines pl ON pl.id = tr.page_line_id
            JOIN displayable_manuscript_pages dp ON dp.id = pl.page_id
            JOIN licenses tl ON tl.id = tr.transcription_license_id
            WHERE tr.id = %s
              AND tr.review_status = 'reviewed'
              AND tl.review_status = 'verified' AND tl.allows_display = TRUE
            """,
            (revision_id,),
        ).fetchone()
        if revision is None:
            raise HTTPException(status_code=404, detail="Reviewed transcription revision not found")
        candidates = connection.execute(
            """
            SELECT c.token_index, c.surface_form, c.candidate_rank,
                   de.id AS dictionary_entry_id, de.lemma, de.normalized_lemma,
                   s.id AS dictionary_sense_id, s.sense_number, s.gloss,
                   s.gloss_language, s.definition, ds.title AS source_title,
                   ds.bibliographic_citation, ds.source_uri
            FROM word_dictionary_candidates c
            JOIN dictionary_entries de ON de.id = c.dictionary_entry_id
            JOIN dictionary_entry_senses s ON s.dictionary_entry_id = de.id
            JOIN dictionary_sources ds ON ds.id = de.source_id
            JOIN licenses el ON el.id = de.license_id
            JOIN licenses sl ON sl.id = ds.license_id
            JOIN licenses sel ON sel.id = s.license_id
            WHERE c.revision_id = %s
              AND de.dialect_code = 'CPA' AND de.entry_status = 'reviewed'
              AND s.sense_status = 'reviewed'
              AND el.review_status = 'verified' AND el.allows_display = TRUE
              AND sl.review_status = 'verified' AND sl.allows_display = TRUE
              AND sel.review_status = 'verified' AND sel.allows_display = TRUE
            ORDER BY c.token_index, c.candidate_rank, s.sense_number
            """,
            (revision_id,),
        ).fetchall()
        annotations = connection.execute(
            """
            SELECT id, start_offset, end_offset, segment_text,
                   reading_status, note
            FROM transcription_annotations
            WHERE revision_id = %s
            ORDER BY start_offset, end_offset, id
            """,
            (revision_id,),
        ).fetchall()
    source_text = revision["text_syriac"]
    return {
        "revision": _row(revision),
        "source_text_sha256": hashlib.sha256(source_text.encode("utf-8")).hexdigest(),
        "dictionary_candidates": [_row(item) for item in candidates],
        "reading_annotations": [_row(item) for item in annotations],
        "generation_performed": False,
    }


@router.get("/suggestions/{suggestion_id}")
def get_translation_suggestion(
    suggestion_id: int,
    user: dict[str, Any] = Depends(expert_user),
) -> dict[str, Any]:
    with _connect() as connection:
        suggestion = connection.execute(
            """
            SELECT ts.id, ts.revision_id, ts.target_language, ts.suggestion_text,
                   ts.status, ts.model_identifier, ts.prompt_version, ts.generated_at,
                   ts.source_text_sha256, ts.created_by, ts.reviewed_by,
                   ts.reviewed_at, ts.review_note, tr.text_syriac
            FROM translation_suggestions ts
            JOIN transcription_revisions tr ON tr.id = ts.revision_id
            WHERE ts.id = %s
            """,
            (suggestion_id,),
        ).fetchone()
        if suggestion is None:
            raise HTTPException(status_code=404, detail="Translation suggestion not found")
        evidence = connection.execute(
            """
            SELECT e.id, e.evidence_role, e.retrieval_rank, e.locator,
                   e.dictionary_entry_id, e.dictionary_sense_id,
                   e.annotation_id, e.bibliography_id
            FROM translation_suggestion_evidence e
            WHERE e.suggestion_id = %s
            ORDER BY e.evidence_role, e.retrieval_rank NULLS LAST, e.id
            """,
            (suggestion_id,),
        ).fetchall()
    result = _row(suggestion)
    result.pop("text_syriac", None)
    result["current_source_text_sha256"] = hashlib.sha256(
        suggestion["text_syriac"].encode("utf-8")
    ).hexdigest()
    result["evidence"] = [_row(item) for item in evidence]
    return result


@router.post("/suggestions/{suggestion_id}/review")
def review_translation_suggestion(
    suggestion_id: int,
    payload: SuggestionReviewInput,
    user: dict[str, Any] = Depends(expert_user),
) -> dict[str, Any]:
    target_status = "accepted" if payload.decision == "accept" else "rejected"
    with _connect() as connection:
        with connection.cursor() as cursor:
            suggestion = cursor.execute(
                """
                SELECT ts.id, ts.revision_id, ts.status, ts.source_text_sha256,
                       ts.created_by, tr.text_syriac, tr.review_status,
                       (SELECT COUNT(*) FROM translation_suggestion_evidence e
                        WHERE e.suggestion_id = ts.id) AS evidence_count
                FROM translation_suggestions ts
                JOIN transcription_revisions tr ON tr.id = ts.revision_id
                WHERE ts.id = %s
                FOR UPDATE OF ts
                """,
                (suggestion_id,),
            ).fetchone()
            if suggestion is None:
                raise HTTPException(status_code=404, detail="Translation suggestion not found")
            if suggestion["status"] != "unreviewed_suggestion":
                raise HTTPException(status_code=409, detail="Translation suggestion is no longer pending review")
            if suggestion["created_by"] == user["id"]:
                raise HTTPException(status_code=403, detail="A contributor cannot review their own suggestion")
            if suggestion["review_status"] != "reviewed":
                raise HTTPException(status_code=409, detail="The source transcription is no longer reviewed")
            current_hash = hashlib.sha256(suggestion["text_syriac"].encode("utf-8")).hexdigest()
            if suggestion["source_text_sha256"] and suggestion["source_text_sha256"].strip() != current_hash:
                raise HTTPException(status_code=409, detail="Source transcription changed after this suggestion was created")
            if payload.decision == "accept" and (
                suggestion["source_text_sha256"] is None or suggestion["evidence_count"] < 1
            ):
                raise HTTPException(status_code=409, detail="A grounded source snapshot and at least one evidence link are required")
            updated = cursor.execute(
                """
                UPDATE translation_suggestions
                SET status = %s, reviewed_by = %s, reviewed_at = NOW(), review_note = %s
                WHERE id = %s AND status = 'unreviewed_suggestion'
                RETURNING id, revision_id, status, reviewed_by, reviewed_at, review_note
                """,
                (target_status, user["id"], payload.note, suggestion_id),
            ).fetchone()
            _audit(cursor, user["id"], "translation.suggestion_reviewed", None, {
                "suggestion_id": suggestion_id, "revision_id": suggestion["revision_id"],
                "decision": payload.decision, "source_text_sha256": current_hash,
                "evidence_count": suggestion["evidence_count"],
            })
    return _row(updated)


@router.get("/request/{revision_id}")
def build_translation_request(
    revision_id: int,
    target_language: str = Query(min_length=2, max_length=64),
    user: dict[str, Any] = Depends(expert_user),
) -> dict[str, Any]:
    """Build a versioned, evidence-constrained request payload; never calls a model."""
    from app.translation_contract import build_grounded_translation_request

    context = get_translation_context(revision_id, user)
    return build_grounded_translation_request(context, target_language)
