# Tirs — Repository Agent Instructions

## Project purpose
Build Tirs (طِرْس), a scholarly platform for preserving and studying Christian Palestinian Aramaic (CPA). Prioritize source provenance, scholarly accuracy, rights compliance, and reproducible engineering.

## Non-negotiable repository rules
- Do not modify `README.md` or `LICENSE` unless the repository owner explicitly approves it.
- Do not merge pull requests or push changes to `main` without explicit owner approval.
- Work on the current feature branch and use small, reviewable commits.
- Never add credentials, API keys, access tokens, private keys, production dumps, or real user data.
- Never fabricate manuscript records, shelfmarks, transcriptions, lexical meanings, citations, or test results.
- Keep the default interface language English; Arabic must be supported with correct RTL layout.
- Preserve Syriac Unicode, including U+0727.

## Rights and research-data policy
- Publicly accessible does not mean reusable. Do not download, mirror, publish, or train on manuscript images or transcriptions merely because they are viewable online.
- Catalogue metadata may be recorded as factual references with institution, shelfmark, catalogue URI, citation, and uncertainty notes. Do not copy protected catalogue prose or imply image/text permission.
- Assess rights separately for metadata, manuscript images, transcriptions, dictionary entries, and scholarly publications.
- Record display, download, redistribution, and model-training permissions separately. Unknown or ambiguous permissions mean deny/hold, not allow.
- CC BY permissions require attribution and must be scoped to the exact work covered. Third-party images or excerpts may have different rights.
- Never infer training permission from permission to read, display, download, or redistribute.
- Only publish dictionary entries when both the entry and its source have verified display rights.
- Only allow training when explicit training permission and the required expert approval are both present.
- Do not add real manuscript images or content before rights are verified. Use clearly synthetic fixtures only in tests.

## Engineering rules
- Database changes must be additive SQL migrations, ordered and documented in `backend/migrations/README.md`.
- Migrations must be safe to run once through the migration runner and must not silently erase data.
- Keep public API read-only until authentication and authorization are implemented and tested.
- Do not expose private object-storage keys, hashes, or restricted assets through public APIs.
- Add unit and PostgreSQL integration tests for schema and rights gates.
- Run backend tests and frontend type-check/build; report exact outcomes.
- Avoid unrelated refactors. Keep code compatible with the existing FastAPI, PostgreSQL, React, TypeScript, and Vite stack.

## Collaboration
- If a decision depends on uncertain rights, record it as pending and continue with safe metadata-only work.
- Ask the owner only for credentials, permissions, legal determinations, or decisions that cannot be responsibly inferred.
- Do not ask the owner to repeat information already present in the repository or its history.
