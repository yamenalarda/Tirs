"""Expert-only, read-only validation endpoint for translation candidates."""
from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Body, Depends, Query

from app.translation import expert_user, get_translation_context
from app.translation_contract import build_grounded_translation_request
from app.translation_validation import validate_grounded_translation_candidate

router = APIRouter(prefix="/api/v1/expert/translations", tags=["grounded translation"])


@router.post("/validate/{revision_id}")
def validate_translation_candidate(
    revision_id: int,
    candidate: dict[str, Any] = Body(...),
    target_language: str = Query(min_length=2, max_length=64),
    user: dict[str, Any] = Depends(expert_user),
) -> dict[str, Any]:
    """Validate a submitted candidate without saving, generating, or approving it."""
    context = get_translation_context(revision_id, user)
    request = build_grounded_translation_request(context, target_language)
    return validate_grounded_translation_candidate(request, candidate)
