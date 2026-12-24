"""Deterministic validation for externally supplied grounded translation candidates.

This module never generates, stores, or approves a translation.
"""
from __future__ import annotations

import hashlib
import re
from typing import Any


def validate_grounded_translation_candidate(
    request: dict[str, Any], candidate: dict[str, Any]
) -> dict[str, Any]:
    errors: list[dict[str, Any]] = []

    def reject(code: str, path: str, message: str) -> None:
        errors.append({"code": code, "path": path, "message": message})

    expected_keys = {
        "prompt_version", "target_language", "source_text_sha256",
        "translation", "segments", "overall_uncertainties",
    }
    extra = set(candidate) - expected_keys
    missing = expected_keys - set(candidate)
    for key in sorted(missing):
        reject("missing_field", key, "Required field is missing.")
    for key in sorted(extra):
        reject("unexpected_field", key, "Field is not part of the candidate contract.")

    if candidate.get("prompt_version") != request.get("prompt_version"):
        reject("prompt_version_mismatch", "prompt_version", "Candidate prompt version does not match the request.")
    if candidate.get("target_language") != request.get("target_language"):
        reject("target_language_mismatch", "target_language", "Candidate target language does not match the request.")

    request_input = request.get("input")
    if not isinstance(request_input, dict):
        request_input = {}
    source = request_input.get("source_text")
    expected_hash = request.get("source_text_sha256")
    supplied_hash = candidate.get("source_text_sha256")
    if not isinstance(source, str):
        reject("invalid_request_source", "request.input.source_text", "Request source text is unavailable.")
        source = ""
    actual_hash = hashlib.sha256(source.encode("utf-8")).hexdigest()
    if expected_hash != actual_hash:
        reject("request_hash_invalid", "request.source_text_sha256", "Request source hash does not match its exact source text.")
    if not isinstance(supplied_hash, str) or not re.fullmatch(r"[0-9a-f]{64}", supplied_hash):
        reject("invalid_source_hash", "source_text_sha256", "A lowercase SHA-256 digest is required.")
    elif supplied_hash != expected_hash:
        reject("source_hash_mismatch", "source_text_sha256", "Candidate was prepared against a different source snapshot.")

    if not isinstance(candidate.get("translation"), str):
        reject("invalid_translation", "translation", "Translation must be a string.")

    uncertainties = candidate.get("overall_uncertainties")
    if not isinstance(uncertainties, list) or any(not isinstance(item, str) for item in uncertainties):
        reject("invalid_uncertainties", "overall_uncertainties", "Overall uncertainties must be an array of strings.")

    dictionary_items = request_input.get("dictionary_candidates", [])
    annotation_items = request_input.get("reading_annotations", [])
    if not isinstance(dictionary_items, list):
        dictionary_items = []
    if not isinstance(annotation_items, list):
        annotation_items = []
    dictionary_ids = {
        item.get("dictionary_sense_id")
        for item in dictionary_items
        if isinstance(item, dict) and type(item.get("dictionary_sense_id")) is int
    }
    annotation_ids = {
        item.get("id")
        for item in annotation_items
        if isinstance(item, dict) and type(item.get("id")) is int
    }

    segments = candidate.get("segments")
    if not isinstance(segments, list):
        reject("invalid_segments", "segments", "Segments must be an array.")
        segments = []

    segment_keys = {"source_quote", "translation", "evidence_refs", "certainty", "notes"}
    for index, segment in enumerate(segments):
        path = f"segments[{index}]"
        if not isinstance(segment, dict):
            reject("invalid_segment", path, "Each segment must be an object.")
            continue
        for key in sorted(segment_keys - set(segment)):
            reject("missing_field", f"{path}.{key}", "Required field is missing.")
        for key in sorted(set(segment) - segment_keys):
            reject("unexpected_field", f"{path}.{key}", "Field is not part of the segment contract.")

        quote = segment.get("source_quote")
        if not isinstance(quote, str) or not quote:
            reject("empty_source_quote", f"{path}.source_quote", "Source quote must be a non-empty string.")
        elif quote not in source:
            reject("source_quote_not_found", f"{path}.source_quote", "Quote is not an exact contiguous substring of the immutable source.")

        if not isinstance(segment.get("translation"), str):
            reject("invalid_segment_translation", f"{path}.translation", "Segment translation must be a string.")
        notes = segment.get("notes")
        if not isinstance(notes, str):
            reject("invalid_notes", f"{path}.notes", "Notes must be a string.")
        certainty = segment.get("certainty")
        if not isinstance(certainty, str) or certainty not in {"clear", "uncertain"}:
            reject("invalid_certainty", f"{path}.certainty", "Certainty must be clear or uncertain.")
        elif certainty == "uncertain" and (not isinstance(notes, str) or not notes.strip()):
            reject("uncertainty_without_note", f"{path}.notes", "Uncertain segments must explain the uncertainty.")

        refs = segment.get("evidence_refs")
        if not isinstance(refs, list) or not refs:
            reject("evidence_required", f"{path}.evidence_refs", "Each segment must cite at least one supplied evidence item.")
            continue
        for ref_index, ref in enumerate(refs):
            ref_path = f"{path}.evidence_refs[{ref_index}]"
            if not isinstance(ref, dict) or set(ref) != {"type", "id"}:
                reject("invalid_evidence_reference", ref_path, "Evidence reference must contain only type and id.")
                continue
            ref_type, ref_id = ref.get("type"), ref.get("id")
            if type(ref_id) is not int or ref_id < 1:
                reject("invalid_evidence_id", f"{ref_path}.id", "Evidence id must be a positive integer.")
            elif ref_type == "dictionary_sense" and ref_id not in dictionary_ids:
                reject("unknown_evidence_id", ref_path, "Dictionary sense id was not supplied in this request.")
            elif ref_type == "reading_annotation" and ref_id not in annotation_ids:
                reject("unknown_evidence_id", ref_path, "Reading annotation id was not supplied in this request.")
            elif not isinstance(ref_type, str) or ref_type not in {"dictionary_sense", "reading_annotation"}:
                reject("invalid_evidence_type", f"{ref_path}.type", "Evidence type is not supported.")

    return {
        "valid": not errors,
        "errors": errors,
        "source_text_sha256": actual_hash,
        "persisted": False,
        "generation_performed": False,
    }
