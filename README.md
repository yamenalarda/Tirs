<div align="center">
  <img src="assets/tirs-logo.svg" alt="TIRS — Christian Palestinian Aramaic Heritage" width="720" />
  <br />
  <strong>A digital workspace for reading, preserving, and studying Christian Palestinian Aramaic heritage.</strong>
  <br /><br />
  <a href="https://github.com/yamenalarda/Tirs/actions"><img src="https://img.shields.io/github/actions/workflow/status/yamenalarda/Tirs/backend-tests.yml?branch=main&label=CI&logo=github" alt="CI status" /></a>
  <a href="https://github.com/yamenalarda/Tirs"><img src="https://img.shields.io/github/last-commit/yamenalarda/Tirs?logo=git" alt="Last commit" /></a>
  <a href="https://github.com/yamenalarda/Tirs"><img src="https://img.shields.io/github/repo-size/yamenalarda/Tirs" alt="Repository size" /></a>
  <br /><br />
</div>

---

## About Tirs

**Tirs (طِرْس)** is a digital research platform dedicated to the preservation and study of Christian Palestinian Aramaic heritage. It brings manuscript-oriented research workflows into one place: organizing sources and pages, recording scholarly transcriptions, reviewing readings, and preparing structured linguistic data for future research.

The project is being developed as a careful digital foundation first. Public deployment and data preparation are separate from any model-training activity.

## What the platform is being built to support

- **Manuscript workspace** — organize manuscript records, pages, and associated images.
- **Transcription and review** — preserve text readings with review-oriented workflows and provenance.
- **Language resources** — manage lexical resources and dictionary data.
- **Grounded translation** — support translation workflows tied to recorded source material.
- **Structured research export** — prepare scholarly data for interoperable formats, including TEI P5.
- **Access control and traceability** — manage user roles and preserve important review history.

> Tirs is an evolving research platform. Feature availability and completeness vary by milestone; the project does not claim full manuscript coverage or finished automated transcription.

## Project architecture

| Layer | Technology | Responsibility |
|---|---|---|
| Web interface | React, TypeScript, Vite | Research workspace and browser UI |
| API | Python, FastAPI | Authentication, research workflows, and application services |
| Database | PostgreSQL | Structured records, users, and application state |
| Frontend hosting | Cloudflare Pages | Public web interface and same-origin API proxy |
| Object storage | Cloudflare R2 (planned integration) | Durable storage for manuscript images and private research files |

The frontend communicates with the API through relative `/api/` routes. The Pages Function forwards those requests to the separately hosted API origin.

## Technology

<p>
  <img alt="React" src="https://img.shields.io/badge/React-2024?logo=react&logoColor=61DAFB&labelColor=20232a&color=20232a" />
  <img alt="TypeScript" src="https://img.shields.io/badge/TypeScript-5.x-3178C6?logo=typescript&logoColor=white" />
  <img alt="Vite" src="https://img.shields.io/badge/Vite-6.x-646CFF?logo=vite&logoColor=white" />
  <img alt="FastAPI" src="https://img.shields.io/badge/FastAPI-Python-009688?logo=fastapi&logoColor=white" />
  <img alt="PostgreSQL" src="https://img.shields.io/badge/PostgreSQL-16-4169E1?logo=postgresql&logoColor=white" />
  <img alt="Cloudflare" src="https://img.shields.io/badge/Cloudflare-Pages%20%2B%20R2-F38020?logo=cloudflare&logoColor=white" />
</p>

## Run locally

### Requirements

- Docker Engine and Docker Compose plugin
- Git

### Start the development environment

```bash
git clone https://github.com/yamenalarda/Tirs.git
cd Tirs
docker compose up --build
```

Use the frontend and API addresses printed by Docker Compose. For production-shaped local testing, see the deployment guide below.

### Production deployment guide

See [M11 — Deployment and public demo readiness](docs/M11_DEPLOYMENT_AND_DEMO.md) for the production Compose topology, Cloudflare Pages settings, environment configuration, migrations, and operational checks.

## Language support

The interface is designed with English as the default language, with Arabic support and right-to-left layout when Arabic is selected. The platform's subject matter and data model are focused on Christian Palestinian Aramaic.

## Current status

- M0–M11 implementation milestones have been merged into `main`.
- Production-shaped Docker build and smoke-test workflows are in place.
- Cloudflare Pages frontend integration is prepared.
- Cloudflare R2 object-storage adapter and the live hosted deployment are still to be completed and verified.
- No public production URL is being claimed at this stage.
- Model training and inference workers are not part of the web deployment.

Follow the [GitHub Actions](https://github.com/yamenalarda/Tirs/actions) page for the latest automated checks.

## Documentation

- [Deployment and public demo readiness](docs/M11_DEPLOYMENT_AND_DEMO.md)
- [All project documentation](docs/README.md)

## Project principles

1. **Preservation first** — protect source material and maintain stable records.
2. **Traceability** — keep research decisions and revisions reviewable.
3. **Scholarly caution** — distinguish recorded evidence from interpretation or automated suggestions.
4. **Interoperability** — prefer structured formats that can be reused by researchers.
5. **Responsible automation** — automated outputs should remain reviewable and should not replace scholarly judgment.

## Contributing

Issues and focused pull requests are welcome. Please describe the research use case, expected behavior, and relevant test coverage when proposing a change.

## License

A project license has not yet been declared. Until a license is added, the repository is provided without an express open-source license; reuse and redistribution rights should not be assumed.
