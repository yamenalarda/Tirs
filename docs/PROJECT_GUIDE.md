# Project guide

Tirs is organized around research capabilities and operational responsibilities. These descriptive names replace internal milestone shorthand in user-facing documentation.

## Delivery areas

1. **Platform foundation** — repository conventions, application skeleton, database baseline, and development environment.
2. **Accounts and governance** — authentication, researcher/expert/admin roles, permissions, and audit history.
3. **Research catalogue** — manuscript sources, collections, folios, catalogue metadata, and bibliography.
4. **Manuscript transcription workspace** — page images, line regions, transcription editing, revision history, and review workflow.
5. **Handwritten-text research tools** — dataset preparation, model registry, and evaluation interfaces. These are separate from any decision to run training or inference.
6. **Dictionary data management** — structured lexical records, import, validation, and lookup.
7. **Source-grounded translation** — translation requests and validation contracts tied to recorded evidence.
8. **Scholarly data exchange** — TEI P5 export and interoperable research snapshots.
9. **Review integrity** — expert review provenance and reproducible snapshots.
10. **Deployment and public access** — frontend hosting, API routing, database operations, private manuscript storage, and production verification.

## Repository layout

- `frontend/` — React and TypeScript browser application; `public/` contains static assets and `src/` contains application code and workspaces.
- `backend/` — FastAPI application, domain services, and API configuration.
- `backend/migrations/` — ordered PostgreSQL schema and data migrations.
- `docs/` — architecture, scholarly workflow, data contracts, and operational guides.
- `assets/` — repository-level identity and reference artwork.
- `.github/workflows/` — automated build, test, and deployment-readiness checks.
- `.devcontainer/` — reproducible development-container configuration.

## Naming rules

Use descriptive capability names in documentation, pull requests, and status updates. Keep database migration numbers and stable API identifiers unchanged because they are execution and compatibility identifiers, not phase names.

## Deployment boundary

Repository implementation and CI checks do not equal a live public deployment. Hosting projects, production database and storage resources, secrets, DNS, and end-to-end verification must be completed before publishing a public URL. Model training and inference are separate and are not started by deployment preparation.
