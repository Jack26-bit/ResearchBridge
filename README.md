# ResearchBridge

MCP-based research intelligence for AI coding agents. This repository is the P0 backend and MCP vertical slice: academic search, PDF ingestion, pgvector retrieval, cited summaries and Q&A, comparison, REST API and MCP tools.

## Architecture

```mermaid
flowchart LR
    subgraph Browser
        Web[React web app]
        Ext[Chrome extension]
    end
    subgraph Agents
        CC[Claude Code]
        OC[OpenCode]
        AG[Antigravity CLI]
    end
    API[FastAPI REST API]
    MCP[MCP server]
    Services[Service layer<br/>papers · ingestion · intelligence]
    DB[(PostgreSQL<br/>+ pgvector)]
    PDFs[(PDF storage)]
    LLM[LLM provider]
    Sources[Academic APIs<br/>arXiv · OpenAlex · Semantic Scholar · Crossref<br/>Papers with Code · GitHub]

    Web -->|Bearer token| API
    Ext -->|Bearer token| API
    CC -->|stdio| MCP
    OC -->|stdio| MCP
    AG -->|stdio| MCP
    API --> Services
    MCP --> Services
    Services --> DB
    Services --> PDFs
    Services --> LLM
    Services --> Sources
```

The REST API and MCP server are thin adapters over the same service layer. Both
resolve the same bearer token and enforce the same paper ownership rules. Full
text is stored only for open-access papers or user uploads; other records keep
metadata and abstracts. Every response uses the common envelope (`status`,
`data`, `sources`, `warnings`, `error`).

## Prerequisites

- Python 3.11+
- Docker Desktop with Compose
- Node.js 20.19+ (for the web app and Chrome extension)

## Quick start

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
```

`seed_demo` prints the user id and API token. Only the token hash is stored in `users.api_token_hash`; the plaintext token is never persisted. The MCP server reads `RESEARCHBRIDGE_API_TOKEN` from `.env`, or from the process environment.

To run the API in Compose instead of a local uvicorn process:

```powershell
docker compose up -d --build
docker compose exec api python -m app.scripts.seed_demo
```

The API is then at `http://localhost:8000` and the same `.env` token and pepper
are passed into the container, so a local MCP server can use the same token. The
first build is large because it installs the CPU PyTorch and
sentence-transformers dependencies.

## Docker database

The `db` service uses `restart: unless-stopped`, so Docker restarts PostgreSQL after a crash or a machine reboot unless you deliberately stop the container. The healthcheck runs `pg_isready` every 5 seconds; the API waits for `service_healthy` before it starts.

Start or restart the database:

```powershell
# Start Docker Desktop first if it is not already running.
docker compose up -d db
docker compose restart db
```

Verify that the container is healthy:

```powershell
docker compose ps
docker compose exec -T db pg_isready -U researchbridge -d researchbridge
```

Follow the logs when the healthcheck fails:

```powershell
docker compose logs -f db
```

`docker compose down` stops the container but keeps the `pgdata` volume. Do not use `docker compose down -v` unless you intend to delete the database.

## LLM configuration

The P0 default is Gemini through Google's OpenAI-compatible endpoint. Set these values in `.env`:

```dotenv
LLM_PROVIDER=gemini
GEMINI_API_KEY=your-key
GEMINI_MODEL=gemini-3.5-flash-lite
LLM_REASONING_EFFORT=low
```

`LLM_API_KEY` takes precedence over `GEMINI_API_KEY` when both are set. `LLM_REASONING_EFFORT` accepts `minimal`, `low`, `medium` or `high`. Provider errors redact the key, and request headers and bodies are not logged. For offline tests and demos, set `LLM_PROVIDER=extractive`. See section 2.8 of `docs/ResearchBridge Documentation Pack.md` for all provider settings.

## Web app

The React + TypeScript app in `web/` talks to the REST API and shows every claim with its evidence. It has Search, Paper view (Summary, Methodology, Results, Future scope, Ask, Citations and Code), Compare, Library and Settings pages.

Start the API first, then:

```powershell
cd web
npm install
npm run dev
```

Open `http://localhost:5173`, go to **Settings**, and paste the token printed by `seed_demo`. The token stays in this browser's local storage. The default API base URL is `http://localhost:8000`; change it in Settings for another environment.

The dev origins are allowed by `CORS_ORIGINS` in `.env` (default: `localhost`/`127.0.0.1` on ports 5173 and 4173). Keep that list narrow in production. `npm test` runs the component tests for the evidence and provenance badge components, and `npm run build` creates `web/dist`. When serving the production build, configure the host to fall back to `index.html` for client-side routes.

## Chrome extension

The Manifest V3 extension in `extension/` brings the same evidence-first views to the page where the paper is being read. It has Summary, Ask, Future scope, Code and Compare tabs, plus a popup for quick save. Evidence, provenance badges and warnings are rendered with the same components as the web app.

Build and load it:

```powershell
cd extension
npm install
npm run typecheck
npm run build
```

Open `chrome://extensions`, enable **Developer mode**, choose **Load unpacked**, and select `extension/dist` (not `extension/`). Open the side panel, go to **Settings**, and paste the token printed by `seed_demo`. The default API base URL is `http://localhost:8000`.

Permissions are limited to `activeTab`, `storage` and `sidePanel`, plus host access to localhost and the supported paper sites. Detection is local; a page URL is sent to the API only after the user clicks Load, Save, Ask or another action. For PDFs the extension sends the PDF URL to the backend and never scrapes Chrome's PDF viewer. The token is stored in `chrome.storage.local`, never in page context. A custom API origin must use HTTPS, or plain HTTP on localhost/127.0.0.1; remote plain HTTP is rejected so the token is never sent in clear text. A custom HTTPS origin requests optional host permission for that origin only when settings are saved.

The backend accepts Chrome extension origins through `CORS_ORIGIN_REGEX` (default: `chrome-extension://[a-p]{32}`). The full manual acceptance checklist, including the MCP retrieval check, is in [`docs/extension-testing.md`](docs/extension-testing.md).

## REST API

```powershell
.\.venv\Scripts\uvicorn app.main:app --app-dir backend --reload
```

All endpoints require `Authorization: Bearer <token>` and return the common envelope (`status`, `data`, `sources`, `warnings`, `error`).

```powershell
$headers = @{ Authorization = "Bearer $env:RESEARCHBRIDGE_API_TOKEN" }
Invoke-RestMethod "http://localhost:8000/v1/papers/search?query=attention" -Headers $headers
```

P0 routes: `/v1/papers/search`, `/v1/papers/resolve`, `/v1/papers/upload`, `/v1/papers/{id}`, `/v1/papers/{id}/sections`, `/summary`, `/methodology`, `/results`, `/ask`, `/v1/compare`, `/v1/library`, `/v1/jobs/{id}`.

P1 routes: `GET /v1/papers/{id}/future-scope` (optional `include_limitations=false`), `POST /v1/projects/analyse`, `POST /v1/projects/suggestions`, `GET /v1/papers/{id}/citations`, `GET /v1/papers/{id}/implementations`, `POST /v1/papers/{id}/equations/explain`, `POST /v1/research-gaps`.

## Project analysis

`analyse_project` takes a project summary and an optional list of files the user
explicitly allows. Relative paths resolve against `PROJECT_ROOT` (default: the
repository root). Absolute paths are accepted only when they are inside
`PROJECT_ROOT`; anything outside is skipped with an `outside the project root`
reason. It reads only the summary and those listed UTF-8 text files. It never
opens `.env`, `.env.*`, `*.env`, `*.pem`, `*.key`, `*.p12`, `*.pfx`, `*.jks`,
`*.keystore`, `*.secret`, `.netrc`, `.npmrc`, `.pypirc`, `.htpasswd`, paths
containing `secret`, `credential`, `private_key`, `api_key`, `apikey`,
`access_key`, `id_rsa`, `id_dsa` or `id_ed25519`, the `.git`, `.ssh`, `.aws`,
`.azure`, `.gnupg`, `.kube` or `.docker` directories, directories, missing
files, non-UTF-8 files, files larger than 120 KB, or more than 20 files. The
total text sent to the model is capped at 200,000 characters. Every response
lists `files_read`, `files_skipped` with the reason, and a `read_policy` string.
Secret-like paths are refused before any open call and produce a
`SECRET_FILE_BLOCKED` warning.

## MCP server

The server speaks MCP over stdio and uses the same services and bearer-token lookup as REST. Run the seed script before starting it.

Verified setup, per-tool results and transcripts for Claude Code, OpenCode and Google Antigravity are in [`docs/clients.md`](docs/clients.md).

| Client | Version tested | Registration | Status |
| --- | --- | --- | --- |
| Claude Code | 2.1.175 | `claude mcp add researchbridge "C:\path\to\ResearchBridge\scripts\run_mcp_server.cmd"` | Connection verified 2 December 2026; per-tool matrix not rerun on 4 December |
| OpenCode | 2.3.0 | `opencode mcp add researchbridge -- "C:\path\to\ResearchBridge\scripts\run_mcp_server.cmd"` | All 15 tools exercised |
| Google Antigravity CLI | 1.5.24 | `agy mcp add researchbridge "C:\path\to\ResearchBridge\scripts\run_mcp_server.cmd"` | All 15 tools exercised; CLI only, not the IDE or desktop app |

Claude Code (Windows):

```powershell
claude mcp add researchbridge "C:\path\to\ResearchBridge\scripts\run_mcp_server.cmd"
claude mcp list
```

The full Claude Code walkthrough, including troubleshooting and the verified transcript, is in [`docs/mcp-setup.md`](docs/mcp-setup.md). `scripts/run_mcp_server.cmd` sets `PYTHONPATH` and starts `python -m mcp_server.server`; using the launcher avoids PowerShell parsing `-m` as a Claude Code option.

Generic stdio configuration (Claude Desktop-style):

```json
{
  "mcpServers": {
    "researchbridge": {
      "command": "C:\\path\\to\\ResearchBridge\\scripts\\run_mcp_server.cmd"
    }
  }
}
```

OpenCode (`opencode.json`):

```json
{
  "$schema": "https://opencode.ai/config.json",
  "mcp": {
    "servers": {
      "researchbridge": {
        "type": "local",
        "command": ["C:\\path\\to\\ResearchBridge\\scripts\\run_mcp_server.cmd"]
      }
    }
  }
}
```

Antigravity (`mcp_config.json`):

```json
{
  "mcpServers": {
    "researchbridge": {
      "command": "C:\\path\\to\\ResearchBridge\\scripts\\run_mcp_server.cmd",
      "args": [],
      "env": {},
      "timeoutSeconds": 600
    }
  }
}
```

Tools: `search_papers`, `get_paper`, `read_paper`, `summarize_paper`, `extract_methodology`, `extract_results`, `extract_future_scope`, `analyse_project`, `suggest_improvements`, `find_citations`, `find_implementation`, `explain_equation`, `find_research_gaps`, `ask_paper`, `compare_papers`. Resources: `library://papers` and `paper://{paper_id}`. Prompts: literature review, implementation plan and project improvement.

Tools wait up to 60 seconds for lazy ingestion. If indexing is still running they return `partial` with a `job_id` and retry hint; abstract-only papers answer with an `ABSTRACT_ONLY` warning. If a private upload already owns a DOI or arXiv id that a public search result needs, the result is skipped with a `PAPER_UNAVAILABLE` warning rather than exposing another user's upload.

## Demo over three papers

```powershell
.\.venv\Scripts\python.exe demo\ingest_demo.py
.\.venv\Scripts\python.exe demo\mcp_demo.py
.\.venv\Scripts\python.exe demo\project_demo.py
```

`ingest_demo.py` resolves and indexes arXiv `1706.03762` (Transformer), `1810.04805` (BERT) and `2005.11401` (RAG). `mcp_demo.py` starts the real MCP server with stdio, calls `search_papers`, resolves the three papers, calls `summarize_paper` and `compare_papers`, and prints every envelope with its evidence excerpts. `project_demo.py` extracts future scope from the three papers, analyses `demo/sample_project` from an explicit file allowlist, and prints improvement suggestions linked to paper evidence and project facts.

Search depends on public academic APIs, so a Semantic Scholar rate limit can add a `SOURCE_UNAVAILABLE` warning without failing the response.

## Security and compliance

Full-text downloads are limited to open-access records or user uploads, the
licence is shown on each paper, and evidence excerpts are capped at 1,000
characters with a link to the source. `analyse_project` is confined to
`PROJECT_ROOT` and refuses secret-like paths. Private uploads are isolated per
user across REST, MCP tools and MCP resources. The extension asks for a custom
API origin only when settings are saved and rejects remote plain HTTP.

The complete review, including severity-ranked findings, fixes, API terms and
remaining risks, is in [`docs/security-review.md`](docs/security-review.md).

## Tests and lint

```powershell
.\.venv\Scripts\python.exe -m pytest backend/tests -q
.\.venv\Scripts\ruff.exe check backend/app backend/tests backend/alembic mcp_server demo eval
.\.venv\Scripts\python.exe -m pip_audit

cd web
npm test
npm run typecheck
npm run build
npm audit

cd ..\extension
npm run typecheck
npm run build
npm audit
```

## Documentation

- [`docs/demo-script.md`](docs/demo-script.md): end-to-end extension + Claude Code demo with expected outputs.
- [`docs/clients.md`](docs/clients.md): MCP client versions, configuration, per-tool matrix and transcripts.
- [`docs/extension-testing.md`](docs/extension-testing.md): manual Chrome extension acceptance checklist.
- [`docs/security-review.md`](docs/security-review.md): security, privacy and licensing review.
- [`docs/spec-status.md`](docs/spec-status.md): what changed, what was not run, and what a new teammate needs.

## Known limitations

This slice covers P0, the Phase 4 future-scope and project-intelligence tools, the React web app and the Chrome extension. Future-scope extraction and improvement suggestions only use indexed paper passages and the project files explicitly passed to `analyse_project`; empty future scope returns a `NO_FUTURE_SCOPE` warning. The deterministic `extractive` provider is for offline demos/tests; Gemini or another configured provider is required for production-quality summaries. Ingestion uses an in-process background worker rather than a durable queue. Figure and table captions are excluded from indexed body sections; section detection is still heuristic.

The evaluation run and `docs/evaluation-report.md` were not produced; the harness
reports `UNANNOTATED` until humans fill the gold annotations. A clean
`docker compose up` was not verified in this environment because Docker Desktop
was not running. The Claude Code per-tool matrix was not rerun on 4-5 December;
only the 2 December connection check is recorded. The Antigravity IDE/desktop
app and the manual browser extension checklist were not tested. All commits are
local; no deployment was performed. See [`docs/spec-status.md`](docs/spec-status.md)
for the complete list and [`docs/security-review.md`](docs/security-review.md)
for the remaining security risks. `docs/ResearchBridge Documentation Pack.md`
section 2.7 has the full P0 limitation list.
