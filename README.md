<div align="center">
  <img src="assets/tirs-logo.svg" alt="TIRS — Christian Palestinian Aramaic Manuscript Heritage" width="760" />
  <p><strong>Preserving a language through the manuscripts that carry it.</strong></p>
  <p>
    <a href="https://github.com/yamenalarda/Tirs/actions"><img src="https://img.shields.io/github/actions/workflow/status/yamenalarda/Tirs/backend-tests.yml?branch=main&label=build&logo=github" alt="Build status" /></a>
    <a href="https://github.com/yamenalarda/Tirs/commits/main"><img src="https://img.shields.io/github/last-commit/yamenalarda/Tirs?label=updated" alt="Last updated" /></a>
    <a href="https://github.com/yamenalarda/Tirs"><img src="https://img.shields.io/github/repo-size/yamenalarda/Tirs?label=repository" alt="Repository size" /></a>
  </p>
  <p>
    <a href="#about">About</a> ·
    <a href="#research-workspace">Research workspace</a> ·
    <a href="#architecture">Architecture</a> ·
    <a href="#run-locally">Run locally</a> ·
    <a href="#project-status">Status</a>
  </p>
</div>

---

## About

**Tirs (طِرْس)** is a digital research platform for preserving, reading, and studying Christian Palestinian Aramaic heritage. Its purpose is to give manuscript-based scholarship a careful digital home: from cataloguing sources and folios to recording transcriptions, comparing readings, and preparing structured language resources.

The visual identity uses the selected Syriac manuscript folio, paired with the name Tirs in an ink-inspired serif wordmark.

## Research workspace

- **Manuscripts and folios** — organize source records, page images, folio labels, and sequence.
- **Transcription and review** — record readings and revisions in a review-oriented workspace.
- **Lexical resources** — import, organize, and consult dictionary material.
- **Grounded translation** — keep translation work connected to its recorded source material.
- **Structured export** — prepare research data for interoperable formats such as TEI P5.
- **Roles and auditability** — manage access and preserve important research actions.

Tirs is an evolving research platform. Feature availability and completeness vary by milestone; it does not claim complete manuscript coverage or finished automated transcription.

## Architecture

| Layer | Technology | Responsibility |
|---|---|---|
| Web interface | React, TypeScript, Vite | Research workspace and browser UI |
| API | Python, FastAPI | Authentication and research services |
| Database | PostgreSQL | Structured records and application state |
| Frontend hosting | Cloudflare Pages | Public UI and same-origin API proxy |
| Manuscript storage | Cloudflare R2 | Private, durable image objects |

The browser uses relative `/api/` routes. A Cloudflare Pages Function forwards those requests to the separately hosted FastAPI service. PostgreSQL and R2 remain private backend services.

## Run locally

### Requirements

- Docker Engine
- Docker Compose plugin
- Git

### Start the development environment

```bash
git clone https://github.com/yamenalarda/Tirs.git
cd Tirs
docker compose up --build
```

Use the local frontend and API addresses printed by Docker Compose.

### Production-shaped deployment

See [Deployment and public demo readiness](docs/deployment-and-public-demo.md) for Cloudflare Pages settings, the API proxy, private R2 configuration, migrations, and operational checks.

## Language support

The interface defaults to English and supports Arabic with right-to-left layout when selected. The research focus is Christian Palestinian Aramaic.

## Project status

- The platform foundation, research catalogue, transcription workspace, language resources, scholarly export, review controls, and deployment preparation are implemented on `main`.
- Production-shaped Docker build, migration, startup, and smoke-test checks pass in CI.
- Cloudflare Pages build and same-origin API proxy are implemented and type-checked.
- Private Cloudflare R2 storage adapter and automated adapter tests are implemented.
- A live Cloudflare project, R2 bucket, backend host, database service, and public URL still need account-level setup and end-to-end verification.
- Web deployment is separate from any future model training or inference work.

Follow [GitHub Actions](https://github.com/yamenalarda/Tirs/actions) for automated checks.

## Documentation

- [Project guide and delivery areas](docs/PROJECT_GUIDE.md)
- [Deployment and public demo readiness](docs/deployment-and-public-demo.md)
- [Documentation index](docs/README.md)

## Principles

1. **Preservation first** — protect source material and maintain stable records.
2. **Traceability** — keep revisions and research decisions reviewable.
3. **Scholarly caution** — distinguish recorded evidence from interpretation and automated suggestions.
4. **Interoperability** — prefer structured formats that researchers can reuse.
5. **Responsible automation** — keep automated outputs reviewable and subordinate to scholarly judgment.

## Contributing

Focused issues and pull requests are welcome. Please include the research use case, expected behavior, and relevant test coverage.

## License

A project license has not yet been declared. Until a license is added, the repository is provided without an express open-source license; reuse and redistribution rights should not be assumed.
