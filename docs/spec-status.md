# Spec status and deviations

This page records what the repository actually implements, what changed from the
original prompt pack, and what was not run. It is the companion to
[`CLAUDE.md`](../CLAUDE.md) and [`demo-script.md`](demo-script.md).

Last updated: 9 December 2026.

## Built

The P0 vertical slice and the Phase 4/5 extensions are built:

- FastAPI backend with the common envelope, bearer-token auth, PostgreSQL +
  pgvector schema, Alembic migrations and SQLite-compatible tests.
- Academic search and resolution through arXiv, OpenAlex, Semantic Scholar and
  Crossref, with deduplication, throttling, retries, caching and source
  warnings.
- PDF ingestion for open-access papers and user uploads, section detection,
  chunking, embeddings and retrieval.
- Cited summary, methodology, results, future-scope, ask, comparison, citation,
  implementation, equation, research-gap, project-analysis and
  improvement-suggestion services.
- REST API under `/v1`, MCP server over stdio and Streamable HTTP (`--transport http` with bearer-token auth) with 15 tools, two resources and three prompts, plus `scripts/run_mcp_server.sh` for POSIX.
- Startup ingestion job re-queuing (`requeue_unfinished_jobs` in FastAPI `lifespan`) so `queued`/`running` jobs resume after restart.
- `web/Dockerfile`, `web/nginx.conf` (`index.html` fallback), and `web` service in `docker-compose.yml`.
- Controlled-experiment kit (`eval/experiment/`) and [`evaluation-report.md`](evaluation-report.md).
- Redesigned React 19 + TypeScript + Vite 8 web app (`Vellum` light & `Reading Room` dark themes) with self-hosted Fontsource typography, Radix UI primitives, Motion transitions, TanStack Query, Landing evidence-trail hero, Search, 3-column Paper view (Section rail, Marginalia sidenotes, Source drawer, and Equations tab), Compare matrix, Project studio, Research gaps, Library (catalogue cards, ProgressLine, undo toast), Connect, Settings, and `⌘K` Command bar. See [`design-system.md`](design-system.md).
- Restyled Manifest V3 Chrome extension (popup catalogue card + side panel) using the same shared tokens and bundled self-hosted Fontsource fonts without changing manifest permissions.
- Playwright offline E2E suite and automated `@axe-core/playwright` WCAG AA verification across all 9 web pages in both themes (0 violations).
- Shared evidence/badge/warning UI under `shared/`, used by both browser
  clients.
- Security review and fixes for cross-user isolation, project-root confinement,
  PDF SSRF/paywall gating, licence display, excerpt caps and extension origin
  policy. See [`security-review.md`](security-review.md).

## Changed from the original spec

| Item | Change | Reason |
| --- | --- | --- |
| `PaperOut` contract | `owner_id` removed | It leaked ownership and was unused by clients. |
| `analyse_project` paths | Absolute paths outside `PROJECT_ROOT` are rejected; `.git`, `.ssh`, `.aws`, `.azure`, `.gnupg`, `.kube` and `.docker` are blocked | Prevent arbitrary server-file reads and credential exposure. |
| Extension API origin | HTTPS anywhere; plain HTTP only for localhost/127.0.0.1/::1 | A remote HTTP origin would send the bearer token in clear text. |
| Paper deduplication | Owner-scoped at the application layer; a private upload can shadow a public DOI/arXiv id and produces `PAPER_UNAVAILABLE` | The schema keeps global unique DOI/arXiv columns; changing that would be an architecture change. |
| Full-text gating | Crossref/OpenAlex expose a PDF only with an open licence or open-access location; ingestion re-resolves abstract-only DOI records | Prevent downloading closed publisher PDFs. |
| arXiv licence | Displayed as `arXiv terms (see article page)` | arXiv articles do not share one reuse licence. |
| Evidence excerpts | Capped at 1,000 characters | Keep excerpts short and reduce copyright exposure. |
| `find_citations` | Semantic Scholar first, OpenAlex fallback when available | Semantic Scholar is the primary citation source; OpenAlex is the fallback. |
| `find_implementation` | Only repositories linked from the paper, its source pages or Papers with Code | Do not guess repositories. |
| Equation explanation | Only surrounding indexed text; undefined symbols use `defined_in_paper=false` | Do not invent definitions. |
| Research gaps | Aggregate verified future-scope items across papers or a topic | Keep every gap tied to published evidence. |
| Web stack | React 19, TypeScript 5.9, Vite 8, React Router 7, Vitest 5 | Current stable toolchain at build time. |
| Extension build | esbuild bundles; ESM service worker; IIFE content script, side panel and popup | Manifest V3 compatibility and a small build. |
| Shared UI | Top-level `shared/` package | Reuse evidence-first components in web and extension. |
| Token storage | Web: `localStorage`; extension: `chrome.storage.local` | The token must survive reloads in both clients. Treat it as a secret. |
| `pip-audit` | Added to the `dev` extras | Make the dependency audit reproducible. |
| Alembic paths | `script_location` and `prepend_sys_path` use `%(here)s` | `alembic -c backend/alembic.ini` now works from the repository root. |
| Docker image | Copies `demo/` and receives the same token/pepper env vars | The full Compose stack can run the demo project and share a token with a local MCP server. |
| `@fontsource/libre-caslon-display` | Self-hosted display serif font | Phase 3 typography without runtime Google Fonts requests. |
| `@fontsource-variable/source-serif-4` | Self-hosted variable reading serif font (optical-size axis) | Phase 3 reading copy, summaries, and excerpts. |
| `@fontsource/ibm-plex-sans` | Self-hosted UI sans-serif font | Phase 3 navigation, labels, forms, and table headers. |
| `@fontsource/ibm-plex-mono` | Self-hosted monospace font | Phase 3 arXiv IDs, DOIs, page numbers, chunk IDs, and metrics. |
| `motion` | Component and layout transitions | Phase 3 signature evidence-trail, drawer, and matrix transitions. |
| `@phosphor-icons/react` | Light-weight icon family | Phase 3 restrained iconography alongside text labels. |
| `@radix-ui/react-{dialog,popover,tooltip,tabs,select,toast}` | Accessible unstyled UI primitives | Phase 3 keyboard/ARIA-compliant dialogs, drawers, tabs, selects, and toasts. |
| `@tanstack/react-query` | Server-state caching and job polling | Phase 3/4 API queries and async ingestion job polling. |
| `@playwright/test` | End-to-end browser test runner (`devDependencies`) | Phase 6 offline E2E verification and responsive screenshot checks. |
| `@axe-core/playwright` | Automated WCAG AA accessibility checker (`devDependencies`) | Phase 6 automated axe checks across all pages in both themes. |

## Not built or not run

| Item | Status | What is needed |
| --- | --- | --- |
| Prompt 13 evaluation run | Not run | A filled `eval/annotations.csv` (human annotations, no invented values), a running PostgreSQL/pgvector stack, and the demo papers ingested. Then `python -m eval.harness --gold --annotations eval/annotations.csv`. |
| `docs/evaluation-report.md` | Produced (sample run) | Sample run (`d83a8d484d084584a6aeb0f509fb51b6`, extractive) recorded; gold set and controlled experiment remain `UNANNOTATED` until humans fill `eval/annotations.csv` and run participants. |
| Clean `docker compose up` from scratch | Not verified on this host | `docker` is not installed on this machine (`where.exe docker` returned not found). `docker-compose.yml`, `web/Dockerfile`, and `web/nginx.conf` were added, but the composed build was not run. |
| Claude Code per-tool matrix | Connection verified (`2.1.220`) | `claude mcp list` shows `√ Connected`; `claude -p` returned `Not logged in · Please run /login`, so per-tool calls were not run. |
| Antigravity IDE/desktop app | Config registered | Registered in `~/.gemini/config/mcp_config.json`; live IDE session restart was not performed. All 15 tools, 2 resources, and 3 prompts passed via Python MCP stdio client. |
| Manual browser extension checklist | Manual — not run | Unpacked extension loading is not available in the automated browser environment; marked manual — not run in [`extension-testing.md`](extension-testing.md). |
| Deployment / push | Not done | All commits are local. No hosting, TLS, reverse proxy or production secrets were configured. |

## Test status on this build

| Check | Result |
| --- | --- |
| Backend `pytest` | 130 passed, 1 skipped, 1 warning (PyMuPDF `fitz` deprecation) |
| Backend `ruff` | All checks passed |
| Web `npm run typecheck` | Passed |
| Web `npm test` | 3 files, 11 tests passed |
| Web `npm run build` | Passed (code-split routes + bundled fonts) |
| Web Playwright E2E + axe WCAG AA | 2 passed (offline E2E flow + 0 axe violations across 9 routes in light & dark) |
| Extension `npm run typecheck` | Passed |
| Extension `npm run build` | Passed (bundled fonts + `shared/styles/`) |
| `pip-audit` | No known vulnerabilities; local `researchbridge` package skipped |
| `npm audit` (web) | 0 vulnerabilities |
| `npm audit` (extension) | 0 vulnerabilities |
| Eval harness | Sample run (`d83a8d484d084584a6aeb0f509fb51b6`) recorded in [`evaluation-report.md`](evaluation-report.md); gold metrics `UNANNOTATED` |
| Docker Compose | `docker` CLI not installed on this host; Compose file + `web/Dockerfile` updated, stack build not run |

The backend tests use SQLite with hash embeddings and the extractive provider.
They do not exercise the PostgreSQL/pgvector path, a real LLM provider or the
Docker image. The web and extension checks are type/build/unit checks, not a
manual browser acceptance pass.

## What a new teammate needs for the full demo

1. Docker Desktop and a working PostgreSQL/pgvector container.
2. A `.env` with matching `DEMO_API_TOKEN`, `RESEARCHBRIDGE_API_TOKEN` and
   `TOKEN_HASH_PEPPER`.
3. Either `LLM_PROVIDER=extractive` for an offline demo or a configured Gemini /
   OpenAI-compatible provider.
4. `python -m app.scripts.seed_demo`, then the three demo papers ingested with
   `demo/ingest_demo.py`.
5. A Claude Code MCP registration (or OpenCode/Antigravity) pointing at
   `scripts/run_mcp_server.cmd`.
6. A loaded `extension/dist` and the same API token in the side-panel Settings.

Follow [`demo-script.md`](demo-script.md) for the exact prompts and expected
envelope shapes.
