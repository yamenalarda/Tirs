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
    <a href="https://tirs-arc.pages.dev/">Open Tirs</a> ·
    <a href="#research-workspaces">Research workspaces</a> ·
    <a href="#technology-and-hosting">Technology</a> ·
    <a href="#run-locally">Run locally</a> ·
    <a href="#project-status">Status</a>
  </p>
</div>

---

## About

**Tirs (طِرْس)** is a digital research platform for preserving, reading, organizing, and studying Christian Palestinian Aramaic (CPA) manuscript heritage.

It is designed around the manuscript as the primary research object. Researchers can organize manuscript sources and folios, work with page images, line-level material, transcription revisions, lexical material, translation research, and structured scholarly exports.

## Research workspaces

- **Manuscript catalogue** — organize manuscript records, collections, folios, catalogue metadata, and bibliography.
- **Manuscript workspace** — work with page images, line regions, transcription records, revisions, and review.
- **Transcription research tools** — prepare and inspect handwriting-recognition datasets, model records, and evaluation results.
- **Dictionary management** — import, validate, organize, and look up structured lexical records.
- **Source-grounded translation** — keep translation requests and candidate review connected to source evidence.
- **Scholarly export** — prepare structured research data for formats such as TEI P5.
- **Accounts and research governance** — support authentication, role-based access, and auditable research actions.

The presence of a workflow or interface does not mean a trained CPA recognition model is already available. Training and inference run separately from the public web application.

## Technology and hosting

| Component | Technology | Current deployment |
|---|---|---|
| Web application | React, TypeScript, Vite | Cloudflare Pages |
| API | Python, FastAPI | Render free web service |
| Database | PostgreSQL | Prisma Postgres free tier |
| Manuscript object storage | Backblaze B2, S3-compatible API | Private bucket |
| HTR runtime | Kraken 7.3.0 | Isolated worker environment |
| Local development | Docker Compose | Developer-managed |

The public frontend is available at **https://tirs-arc.pages.dev/**. Same-origin `/api/` requests are forwarded to the FastAPI service. PostgreSQL and manuscript storage remain backend-only; B2 credentials are not exposed to the browser.

The deployed API health endpoints are:
- `/api/health` — process health.
- `/api/health/ready` — database readiness.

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

For production hosting and operational configuration, see the [deployment guide](docs/deployment-and-public-demo.md).

## Language support

The interface defaults to **English** and supports **Arabic**, including right-to-left layout when Arabic is selected. The platform's research focus is Christian Palestinian Aramaic.

## Project status

**Current state: deployed research-platform foundation; operational validation and corpus work remain in progress.**

- The frontend is deployed on Cloudflare Pages at https://tirs-arc.pages.dev/.
- The FastAPI backend is deployed on Render at https://tirs-api-z3lj.onrender.com/.
- PostgreSQL is connected; the live readiness endpoint has returned `{"status":"ready","database":"ok"}`.
- The private Backblaze B2 bucket and backend configuration are in place. The live upload/read/private-access/delete diagnostic has not yet passed, so M14 is not marked complete.
- A source-grounded manuscript catalogue now indexes five identified CPA targets and 55 folio/page references; image assets and transcriptions have not yet been added.
- HTR dataset preparation, isolated Kraken training code, and model-evaluation workflows are present in the repository. A real, reviewed CPA training corpus has not yet been assembled and no CPA model is claimed as trained or validated.
- The first administrator account and complete authenticated production workflow still require operational verification.
- Free-tier services may sleep, impose quotas, or change their terms. No paid upgrade or payment card is part of the project plan.

Check [GitHub Actions](https://github.com/yamenalarda/Tirs/actions) for current automated checks. Passing CI does not replace live end-to-end verification.

## Documentation

- [Project guide](docs/PROJECT_GUIDE.md) — project structure and delivery areas.
- [Deployment guide](docs/deployment-and-public-demo.md) — current hosting architecture and operational checks.
- [Documentation index](docs/README.md) — research, data, and operational documentation.
- [Corpus preparation](docs/corpus-preparation-and-validation.md) — validated intake and dataset packaging.
- [HTR workflow](docs/handwriting-recognition-workflow.md) — dataset, training, and evaluation workflow.
- [CPA manuscript source register](docs/cpa-manuscript-source-register.md) — catalogue references and source notes.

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
