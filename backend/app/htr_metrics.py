"""Transparent Unicode-aware HTR evaluation metrics (CER/WER)."""
from __future__ import annotations

import unicodedata
from typing import Any

NORMALIZATIONS = {"none", "NFC", "NFD", "NFKC", "NFKD"}


def _distance(reference: list[str], hypothesis: list[str]) -> int:
    if len(reference) < len(hypothesis):
        reference, hypothesis = hypothesis, reference
    previous = list(range(len(hypothesis) + 1))
    for row, ref_char in enumerate(reference, start=1):
        current = [row]
        for column, hyp_char in enumerate(hypothesis, start=1):
            current.append(min(
                current[column - 1] + 1,
                previous[column] + 1,
                previous[column - 1] + (ref_char != hyp_char),
            ))
        previous = current
    return previous[-1]


def _prepare(value: str, normalization: str) -> str:
    if normalization not in NORMALIZATIONS:
        raise ValueError(f"Unsupported Unicode normalization: {normalization}")
    return value if normalization == "none" else unicodedata.normalize(normalization, value)


def compute_cer_wer(
    reference: str,
    hypothesis: str,
    *,
    normalization: str = "none",
) -> dict[str, Any]:
    """Compute edit-distance CER/WER without silently changing Syriac Unicode.

    CER is measured over Unicode code points. WER tokenizes on Unicode
    whitespace. The caller must record the selected normalization with results.
    """
    reference = _prepare(reference, normalization)
    hypothesis = _prepare(hypothesis, normalization)
    ref_chars, hyp_chars = list(reference), list(hypothesis)
    ref_words, hyp_words = reference.split(), hypothesis.split()
    char_errors = _distance(ref_chars, hyp_chars)
    word_errors = _distance(ref_words, hyp_words)
    return {
        "cer": char_errors / len(ref_chars) if ref_chars else (0.0 if not hyp_chars else None),
        "wer": word_errors / len(ref_words) if ref_words else (0.0 if not hyp_words else None),
        "character_errors": char_errors,
        "word_errors": word_errors,
        "character_count": len(ref_chars),
        "word_count": len(ref_words),
        "normalization": normalization,
        "tokenization": "unicode-whitespace",
        "character_unit": "unicode-code-point",
    }
