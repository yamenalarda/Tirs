# Tirs corpus intake

This directory defines the repository-side layout for corpus preparation. Do not
commit archival image payloads or full transcriptions here. Keep source material
in the configured private asset store and use a JSONL intake manifest to refer
to it.

The line-level intake format and validation rules are documented in
[Corpus preparation and validation](../../docs/corpus-preparation-and-validation.md).

The CLI accepts JPEG, PNG, TIFF, and WebP image files and verifies each image
against its SHA-256 digest. It preserves the supplied Syriac text and produces
a separate NFC derivative during package preparation.

No real manuscript material or fabricated archival records are included in
this repository directory.
