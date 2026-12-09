# ResearchBridge

MCP-based research intelligence for AI coding agents and researchers: academic search across four sources, PDF ingestion, pgvector retrieval, evidence-verified extractions, comparison matrices, grounded project suggestions, FastAPI REST API, MCP server (stdio + Streamable HTTP), React web app, and Manifest V3 Chrome extension. Team 31, REVA University.

## Architecture

```mermaid
flowchart LR
    subgraph Browser
        Web[React web app<br/>Vellum & Reading Room]
        Ext[Chrome extension<br/>MV3 side panel & popup]
    end
    subgraph Agents
        CC[Claude Code]
        OC[OpenCode]
        AG[Antigravity CLI / IDE]
    end
    API[FastAPI REST API]
    MCP[MCP server<br/>stdio · Streamable HTTP]
    Services[Service layer<br/>papers · ingestion · intelligence]
    DB[(PostgreSQL<br/>+ pgvector)]
    PDFs[(PDF storage)]
    LLM[LLM provider<br/>Gemini · OpenAI-compat · extractive]
    Sources[Academic APIs<br/>arXiv · OpenAlex · Semantic Scholar · Crossref<br/>Papers with Code · GitHub]

    Web -->|Bearer token| API
    Ext -->|Bearer token| API
    CC -->|stdio / HTTP| MCP
    OC -->|stdio / HTTP| MCP
    AG -->|stdio / HTTP| MCP
    API --> Services
    MCP --> Services
    Services --> DB
    Services --> PDFs
    Services --> LLM
    Services --> Sources
```

The REST API and MCP server are thin adapters over the same service layer. Both resolve the same SHA-256 hashed bearer token and enforce the same paper ownership rules. Full text is stored only for open-access papers or explicit user uploads; other records keep metadata and abstracts. Every response uses the common envelope (`status`, `data`, `sources`, `warnings`, `error`), and every research claim carries a verified chunk excerpt or returns `not_reported`.

## Prerequisites

- Python 3.11+
- Docker Desktop with Compose (for PostgreSQL + pgvector and the full `db + api + web` stack)
- Node.js 20.19+ (for the web app and Chrome extension)

## Quick start

### Option A: Full Compose stack (`db` + `api` + `web`)

```powershell
Copy-Item .env.example .env
# Edit .env: set DEMO_API_TOKEN, RESEARCHBRIDGE_API_TOKEN, and TOKEN_HASH_PEPPER
# (and GEMINI_API_KEY, or set LLM_PROVIDER=extractive for offline mode).
docker compose up -d --build
docker compose exec api python -m app.scripts.seed_demo
```

- Web app: `http://localhost:5173` (served by nginx with `index.html` fallback for client routes)
- REST API: `http://localhost:8000`

### Option B: Local backend + Vite dev server

```powershell
python -m venv .venv
.\.venv\Scripts\python -m pip install -e ".[dev]"
docker compose up -d db
Copy-Item .env.example .env
# Edit .env: set DEMO_API_TOKEN and RESEARCHBRIDGE_API_TOKEN to the same
# long random value, and set TOKEN_HASH_PEPPER.
cd backend
..\.venv\Scripts\alembic upgrade head
..\.venv\Scripts\python -m app.scripts.seed_demo
cd ..
.\.venv\Scripts\uvicorn app.main:app --app-dir backend --reload
```

`seed_demo` prints the user id and API token. Only the token hash is stored in `users.api_token_hash`; the plaintext token is never persisted. On API startup, `lifespan` automatically re-queues any ingestion jobs left in `queued` or `running` state.

## LLM configuration

The default provider is Gemini through Google's OpenAI-compatible endpoint:

```dotenv
LLM_PROVIDER=gemini
GEMINI_API_KEY=your-key
GEMINI_MODEL=gemini-3.5-flash-lite
LLM_REASONING_EFFORT=low
```

`LLM_API_KEY` takes precedence over `GEMINI_API_KEY` when both are set. `LLM_REASONING_EFFORT` accepts `minimal`, `low`, `medium` or `high`. Provider errors redact keys, and request headers/bodies are not logged. For offline tests and demos, set `LLM_PROVIDER=extractive`. See section 2.8 of [`docs/ResearchBridge Documentation Pack.md`](docs/ResearchBridge%20Documentation%20Pack.md).

## Web app

The React 19 + TypeScript app in `web/` uses the Vellum (light) and Reading Room (dark) design system ([`docs/design-system.md`](docs/design-system.md)) with self-hosted typography (`Libre Caslon Display`, `Source Serif 4`, `IBM Plex Sans`, `IBM Plex Mono`), Radix UI primitives, Motion transitions, and TanStack Query:

- **Landing (`/`)**: Evidence-trail hero demonstration, workflow sequence, real MCP transcript, verified client list, and grounding guarantees.
- **Search (`/search`)**: Multi-source search across arXiv, OpenAlex, Semantic Scholar, and Crossref with year filter and `SOURCE_UNAVAILABLE` notices.
- **Paper view (`/papers/:id`)**: Three-column layout with sticky **Section rail**, reading column, and Tufte **Marginalia** sidenotes (bottom sheet on mobile) + slide-in **Source drawer** with SVG highlighter. Tabs: Summary (`Skim` / `Understand` / `Reproduce`), Methodology, Results, Future scope, Ask, Citations, Code, and Equations.
- **Compare (`/compare`)**: Pick 2–6 papers for a booktabs comparison matrix (`—` for `not_reported`), AI-suggested Key differences, and merged future scope.
- **Project studio (`/project`)**: Explicit file allowlist audit (`read` / `skipped` + verbatim `read_policy`) paired with ranked suggestions separating `■ Published` author statements from `□ AI suggested` changes.
- **Research gaps (`/research-gaps`)**: Cross-paper or topic gap synthesis with verified evidence.
- **Library (`/library`)**: Catalogue cards or dense list, hairline drag-and-drop PDF upload, live typeset `ProgressLine`, and remove with undo toast.
- **Connect (`/connect`)**: One-click copyable MCP configurations (Windows `.cmd`, POSIX `.sh`, Streamable HTTP).
- **Settings (`/settings`)**: API base URL, masked bearer token, Vellum / Reading Room / System theme, and reduced-motion override.
- **Command bar (`⌘K` / `Ctrl K`)**: Quick jump across all routes and actions.

```powershell
cd web
npm install
npm run dev
```

Open `http://localhost:5173`, go to **Settings**, and paste the token printed by `seed_demo`.

## Chrome extension

The Manifest V3 extension in `extension/` shares tokens, self-hosted fonts, provenance marks, and warning notes with the web app (with paper grain disabled for the narrow side panel and no remote font calls).

```powershell
cd extension
npm install
npm run typecheck
npm run build
```

Open `chrome://extensions`, enable **Developer mode**, choose **Load unpacked**, and select `extension/dist`. Permissions remain strictly `activeTab`, `storage`, and `sidePanel`, plus localhost and supported paper origins (custom HTTPS origins request optional host permission only when Settings are saved). See [`docs/extension-testing.md`](docs/extension-testing.md).

## MCP server

The MCP server exposes 15 tools, 2 resources (`library://papers`, `paper://{paper_id}`), and 3 prompts (`literature_review`, `implement_from_paper`, `improve_my_project`) over **stdio** (default) or **Streamable HTTP**:

```powershell
# Local stdio (Windows)
.\scripts\run_mcp_server.cmd

# Local stdio (macOS / Linux)
./scripts/run_mcp_server.sh

# Hosted Streamable HTTP (requires Authorization: Bearer <token>)
.\.venv\Scripts\python.exe -m mcp_server.server --transport http --host 127.0.0.1 --port 8001 --path /mcp
```

| Client | Version tested | Registration | Status |
| --- | --- | --- | --- |
| OpenCode | 2.3.0 | `opencode mcp add researchbridge -- "C:\path\to\ResearchBridge\scripts\run_mcp_server.cmd"` | All 15 tools exercised |
| Google Antigravity CLI | 1.5.24 | `agy mcp add researchbridge "C:\path\to\ResearchBridge\scripts\run_mcp_server.cmd"` | All 15 tools exercised (CLI) |
| Google Antigravity IDE | — | `~/.gemini/config/mcp_config.json` | Config registered; live IDE chat UI restart not exercised |
| Claude Code | 2.1.220 | `claude mcp add researchbridge "C:\path\to\ResearchBridge\scripts\run_mcp_server.cmd"` | Stdio connection verified (`√ Connected`); `claude -p` requires `/login` |
| Python MCP SDK | 2.3.0 | `scripts/run_mcp_server.cmd` & `build_http_app` | All 15 tools, 2 resources, 3 prompts + Streamable HTTP auth verified |

See [`docs/clients.md`](docs/clients.md) and [`docs/mcp-setup.md`](docs/mcp-setup.md) for client configuration JSON and transcripts.

## Tests, lint, accessibility, and evaluation

```powershell
.\.venv\Scripts\python.exe -m pytest backend/tests -q
.\.venv\Scripts\ruff.exe check backend/app backend/tests backend/alembic mcp_server demo eval
.\.venv\Scripts\python.exe -m pip_audit --skip-editable

cd web
npm test
npm run typecheck
npm run build
npm run test:e2e
npm audit

cd ..\extension
npm run typecheck
npm run build
npm audit
```

Evaluation harness (`eval/`) and controlled-experiment kit (`eval/experiment/`):
- Sample run report: [`docs/evaluation-report.md`](docs/evaluation-report.md) (`eval/results/sample.md`).
- Controlled-experiment protocol, tasks, rubric, and recording CLI: [`eval/experiment/README.md`](eval/experiment/README.md).

## Documentation

- [`docs/design-system.md`](docs/design-system.md): Vellum & Reading Room tokens, typography, motion rules, and do-not-use checklist.
- [`docs/demo-script.md`](docs/demo-script.md): end-to-end extension, MCP, and web studio walkthrough.
- [`docs/clients.md`](docs/clients.md): MCP client versions, configuration, per-tool matrix, and transcripts.
- [`docs/extension-testing.md`](docs/extension-testing.md): manual Chrome extension acceptance checklist.
- [`docs/security-review.md`](docs/security-review.md): security, privacy, and licensing review.
- [`docs/evaluation-report.md`](docs/evaluation-report.md): evaluation results and human annotation guide.
- [`docs/spec-status.md`](docs/spec-status.md): implemented scope, dependency log, and unverified items.
- [`docs/ResearchBridge Documentation Pack.md`](docs/ResearchBridge%20Documentation%20Pack.md): full PDR, PRD, tool specs, data model, API spec, and test plan (`v1.0`).

## Known limitations

- **Docker Compose stack build**: `docker` was not installed on the verification host, so `docker compose down -v && docker compose up --build` and `pgvector` live PostgreSQL queries have not yet been executed in this environment (backend/E2E runs used SQLite + `hash` embeddings + `extractive` LLM).
- **Gold annotations & human experiment**: `eval/gold_set.json` and `eval/annotation_template.csv` remain `UNANNOTATED` for human ground-truth fields; `eval/experiment/` awaits human participants and blind reviewers.
- **Manual browser extension checklist**: `docs/extension-testing.md` is marked `manual — not run` (unpacked extension loading is not available in the headless/automated browser environment).
- **Claude Code & Antigravity IDE live chat**: Claude Code `2.1.220` passed `claude mcp list` (`√ Connected`) but could not execute `claude -p` without `/login`; Antigravity IDE config is registered in `~/.gemini/config/mcp_config.json`, while live IDE chat invocation was not restarted/exercised.
- **Ingestion worker**: uses an in-process async task pool with startup re-queuing (`requeue_unfinished_jobs`) rather than an external broker.
- **Section detection & extractive fallback**: section detection is heuristic (excluding figure/table captions from body sections), and `LLM_PROVIDER=extractive` is deterministic for offline testing/demos whereas Gemini (`gemini-3.5-flash-lite`) or another configured provider is intended for production quality.
