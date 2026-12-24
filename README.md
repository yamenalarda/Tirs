<div align="center">
  <img src="assets/6e7f61eb-ee5d-4a0b-a231-54b627a03652.png" alt="Syriac manuscript folio selected as the visual identity of Tirs" width="720" />
  <h1>Tirs</h1>
  <p><strong>Preserving a language through the manuscripts that carry it.</strong></p>
  <p><em>A digital research workspace for Christian Palestinian Aramaic manuscript heritage.</em></p>
  <p>
    <a href="https://github.com/yamenalarda/Tirs/actions"><img src="https://img.shields.io/github/actions/workflow/status/yamenalarda/Tirs/backend-tests.yml?branch=main&label=CI&logo=github" alt="CI status" /></a>
    <a href="https://github.com/yamenalarda/Tirs/commits/main"><img src="https://img.shields.io/github/last-commit/yamenalarda/Tirs?label=last%20updated" alt="Last commit" /></a>
    <a href="https://github.com/yamenalarda/Tirs/blob/main/LICENSE"><img src="https://img.shields.io/badge/license-Apache--2.0-blue.svg" alt="Apache License 2.0" /></a>
  </p>
  <p>
    <a href="#about">About</a> ·
    <a href="#what-you-can-do">Research tools</a> ·
    <a href="#technology">Technology</a> ·
    <a href="#run-locally">Run locally</a> ·
    <a href="#project-status">Status</a>
  </p>
</div>

---

## About

**Tirs (طِرْس)** is a digital research platform for preserving, reading, organizing, and studying Christian Palestinian Aramaic (CPA) manuscript heritage.

It is designed around the manuscript as the primary research object. Researchers can organize manuscript sources and folios, work with transcriptions and revisions, manage lexical material, connect translation work to recorded evidence, and prepare structured scholarly exports.

The name and visual identity are inspired by the manuscript tradition that the project aims to help preserve.

## What you can do

The repository currently includes the following research areas:

- **Manuscript catalogue** — organize manuscript records, collections, folios, catalogue metadata, and bibliography.
- **Manuscript workspace** — work with page images, line-level material, transcription records, revisions, and review.
- **Transcription research tools** — prepare and inspect handwriting-recognition datasets and evaluation records. Automated workers are separate from the web application and are not started by deployment.
- **Dictionary management** — import, validate, organize, and look up structured lexical records.
- **Source-grounded translation** — keep translation requests and candidate review connected to source evidence.
- **Scholarly export** — prepare structured research data for formats such as TEI P5.
- **Accounts and research governance** — support authentication, role-based access, and auditable research actions.

The project is under active development. The presence of a workflow or interface in the repository does not mean that every research process is complete or that a trained recognition model is available.

## Technology

| Component | Technology | Purpose |
|---|---|---|
| Web application | React, TypeScript, Vite | Research interface |
| API | Python, FastAPI | Authentication and application services |
| Database | PostgreSQL | Structured records and application state |
| Frontend hosting target | Cloudflare Pages | Public web interface and API proxy |
| Manuscript object storage target | Cloudflare R2 | Private manuscript image storage |
| Local development | Docker Compose | Reproducible development environment |

The browser sends requests through same-origin `/api/` routes. The Pages Function forwards those requests to the separately hosted API. PostgreSQL and manuscript storage are intended to remain private backend services.

## Run locally

### Requirements

- Git
- Docker Engine
- Docker Compose plugin

### Start the application

```bash
git clone https://github.com/yamenalarda/Tirs.git
cd Tirs
docker compose up --build
```

Open the frontend address reported by Docker Compose. The development API is also available through the local Compose setup.

For production-shaped deployment configuration and the operational checklist, see the [deployment and public demo guide](docs/deployment-and-public-demo.md).

## Language support

The interface defaults to **English** and supports **Arabic**, including right-to-left layout when Arabic is selected. The platform's research focus is Christian Palestinian Aramaic.

## Project status

**Current state: implementation and deployment preparation; not yet publicly deployed.**

- The application foundation and core research workflows are present on `main`.
- Automated CI covers backend tests, frontend build/type checks, and production-shaped deployment checks.
- The Cloudflare Pages build integration and same-origin API proxy are in the repository.
- A private Cloudflare R2 storage adapter is implemented and covered by automated tests.
- A live Pages project, production API host, managed PostgreSQL database, R2 bucket, production secrets, DNS, and HTTPS have not yet been provisioned and verified.
- No public demo URL is available yet.
- Web deployment is separate from any future model training or inference work.

Check the [GitHub Actions runs](https://github.com/yamenalarda/Tirs/actions) for the latest automated results. Passing repository checks do not, by themselves, mean that a live deployment exists.

## Documentation

- [Project guide](docs/PROJECT_GUIDE.md) — project structure and delivery areas.
- [Deployment and public demo readiness](docs/deployment-and-public-demo.md) — hosting architecture, configuration, and release checklist.
- [Documentation index](docs/README.md) — research, data, and operational documentation.

## Project principles

1. **Preservation first** — protect source material and maintain stable records.
2. **Traceability** — keep revisions and research decisions reviewable.
3. **Scholarly caution** — distinguish recorded evidence from interpretation and automated suggestions.
4. **Interoperability** — use structured formats that researchers can reuse.
5. **Human review** — keep research outputs inspectable and subject to scholarly judgment.

## Contributing

Focused issues and pull requests are welcome. Please describe the research use case, expected behavior, and relevant test coverage. See [CONTRIBUTING.md](CONTRIBUTING.md).

## License

This project is licensed under the **Apache License 2.0**. See [LICENSE](LICENSE) for the full license text.
