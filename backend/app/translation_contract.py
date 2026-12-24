"""Versioned prompt and structured-output contract for grounded translation."""
from __future__ import annotations
from typing import Any

PROMPT_VERSION = "tirs-grounded-translation-v1"

SYSTEM_INSTRUCTION = """You are preparing a scholarly translation of Christian Palestinian
Aramaic (CPA) source text. Treat the supplied Syriac transcription as immutable
evidence: do not normalize, repair, transliterate, expand, or silently correct it.

Translate only what the source and supplied evidence support. Dictionary
candidates are evidence, not automatic word meanings: compare supplied senses
with local context and do not force a candidate. Reading annotations describe
editorial uncertainty and must not be treated as certain readings unless their
status is clear. Do not import meanings from another Aramaic dialect as CPA.

Every translated segment must quote an exact, contiguous substring of the
original source text and cite supplied evidence identifiers. Never invent
evidence identifiers or bibliographic facts. If evidence is insufficient,
mark the segment uncertain and explain why rather than guessing. Preserve
names, numbers, repetitions, and ambiguity not resolved by the evidence.

Return only an object matching the supplied JSON Schema. Do not add facts or
historical context unsupported by the supplied context. A translation is a
scholarly proposal, not an authoritative replacement for the transcription."""

RESPONSE_SCHEMA: dict[str, Any] = {
    "type": "object", "additionalProperties": False,
    "required": ["translation", "segments", "overall_uncertainties"],
    "properties": {
        "translation": {"type": "string"},
        "segments": {"type": "array", "items": {
            "type": "object", "additionalProperties": False,
            "required": ["source_quote", "translation", "evidence_refs", "certainty", "notes"],
            "properties": {
                "source_quote": {"type": "string", "minLength": 1},
                "translation": {"type": "string"},
                "evidence_refs": {"type": "array", "items": {
                    "type": "object", "additionalProperties": False,
                    "required": ["type", "id"],
                    "properties": {
                        "type": {"type": "string", "enum": ["dictionary_sense", "reading_annotation"]},
                        "id": {"type": "integer", "minimum": 1},
                    },
                }},
                "certainty": {"type": "string", "enum": ["clear", "uncertain"]},
                "notes": {"type": "string"},
            },
        }},
        "overall_uncertainties": {"type": "array", "items": {"type": "string"}},
    },
}


def build_grounded_translation_request(context: dict[str, Any], target_language: str) -> dict[str, Any]:
    language = target_language.strip()
    if not language or len(language) > 64:
        raise ValueError("target_language must contain 1 to 64 characters")
    if context.get("generation_performed") is not False:
        raise ValueError("translation context must be non-generative")
    revision = context.get("revision")
    if not isinstance(revision, dict) or not isinstance(revision.get("text_syriac"), str):
        raise ValueError("context must contain the exact source transcription")
    digest = context.get("source_text_sha256")
    if not isinstance(digest, str) or len(digest) != 64:
        raise ValueError("context must contain a SHA-256 source snapshot")
    return {
        "prompt_version": PROMPT_VERSION,
        "target_language": language,
        "source_text_sha256": digest,
        "system_instruction": SYSTEM_INSTRUCTION,
        "input": {
            "source_text": revision["text_syriac"],
            "source_language": "Christian Palestinian Aramaic (CPA), Syriac script",
            "transcription_revision_id": revision.get("id"),
            "dictionary_candidates": context.get("dictionary_candidates", []),
            "reading_annotations": context.get("reading_annotations", []),
        },
        "response_schema": RESPONSE_SCHEMA,
        "generation_performed": False,
    }
