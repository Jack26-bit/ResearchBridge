# Security and legal review

Review date: 4 December 2026

Scope: the whole repository at the Prompt 12 commit (`50be577`) plus the Prompt 14
working-tree fixes. This review covers the FastAPI backend, MCP server, React web
app, Chrome extension, ingestion pipeline, academic-source clients and demo/eval
helpers. It is an engineering review, not legal advice.

Method: manual code review, threat modelling of the user-controlled paths, targeted
regression tests, dependency audits and the existing test/lint/build suites.

## Summary

| ID | Severity | Finding | Status |
| --- | --- | --- | --- |
| H-1 | High | Cross-user exposure of private uploads through DOI/arXiv/title deduplication | Fixed |
| H-2 | High | `analyse_project` could read arbitrary server files through absolute paths | Fixed |
| H-3 | High | PDF downloader allowed SSRF and followed unrestricted redirects | Fixed |
| H-4 | High | Closed publisher PDFs could be downloaded and stored as full text | Fixed |
| M-1 | Medium | Crossref/OpenAlex treated PDF links as open access without a licence check | Fixed |
| M-2 | Medium | Evidence excerpts had no maximum length | Fixed |
| M-3 | Medium | Extension accepted remote plain-HTTP API origins | Fixed |
| M-4 | Medium | MCP internal errors returned exception text to the client | Fixed |
| L-1 | Low | `PaperOut` exposed `owner_id` | Fixed |
| L-2 | Low | Project analysis did not block VCS/cloud credential directories | Fixed |
| L-3 | Low | arXiv records had no licence label | Fixed |
| L-4 | Low | Crossref/OpenAlex polite-pool `mailto` did not fall back to `CONTACT_EMAIL` | Fixed |
| L-5 | Low | PDF size was checked only after the full response was read | Fixed with H-3 |
| R-1 | Residual | A private upload can shadow a public DOI/arXiv identifier for other users | Accepted, documented |
| R-2 | Residual | PDF fetch validates DNS before the request, so DNS rebinding is still possible | Accepted, documented |
| R-3 | Residual | No inbound API rate limiting or token expiry/rotation | Accepted, documented |
| R-4 | Residual | Browser tokens live in `localStorage`/`chrome.storage.local` | Accepted, documented |
| R-5 | Residual | Licence metadata can be incomplete or wrong | Accepted, documented |
| R-6 | Residual | Prompt injection cannot be eliminated; evidence checks limit impact | Accepted, documented |

No critical findings. No architecture change was required; all fixes stay inside the
existing service, acquisition and extension layers.

## High-severity findings

### H-1. Cross-user private upload exposure through deduplication

**Before.** `upsert_candidate` looked up papers globally by DOI, arXiv id and
title/year. A private upload owned by another user could therefore be returned by
`search_papers` or `resolve_paper`, including its title, authors, abstract snippet
and identifiers. The same path could merge public metadata into a private row.

**Impact.** Any authenticated user who searched for a paper whose DOI or arXiv id
was already used by another user's private upload could see that upload's metadata.
This violates the per-user isolation requirement.

**Fix.** [`backend/app/services/papers.py`](../backend/app/services/papers.py) now
applies an owner filter (`owner_id IS NULL OR owner_id = current_user`) to search,
resolve and identifier lookups. If an identifier is globally unique but belongs to
an inaccessible private row, `upsert_candidate` returns `None` instead of the row.
`search_papers` emits a `PAPER_UNAVAILABLE` warning and skips that result;
`resolve_paper` returns `NOT_FOUND`. `PaperOut` no longer exposes `owner_id`.

**Verification.** `backend/tests/test_api.py::test_private_upload_is_not_resolved_or_searched_by_another_user`
creates a private upload owned by a second user and checks that the owner can read
it while the first user gets 404 for direct lookup and resolve, and no result plus
`PAPER_UNAVAILABLE` for search.

### H-2. Arbitrary file read through `analyse_project`

**Before.** Relative paths were resolved against `PROJECT_ROOT`, but absolute paths
were accepted as-is. `analyse_project` blocked secret-like file names, yet an
authenticated caller could still ask it to read any other readable server file,
such as `/etc/passwd`, `C:\Windows\win.ini` or another project's source.

**Impact.** Authenticated users could exfiltrate server files through the LLM
payload and the `files_read` response. Secret-file blocking reduced but did not
remove the exposure.

**Fix.** [`backend/app/intelligence/project.py`](../backend/app/intelligence/project.py)
resolves `PROJECT_ROOT`, rejects any resolved path that is not
`is_relative_to(root)`, and reports it as `outside the project root; not read`.
It also blocks `.git`, `.ssh`, `.aws`, `.azure`, `.gnupg`, `.kube` and `.docker`
directories in addition to the existing secret-name and secret-suffix rules. The
root is expanded and resolved once per request.

**Verification.** New tests in `backend/tests/test_intelligence.py` cover files
outside the root, `.git/config`, and project-file prompt injection. The REST test
`test_project_analyse_endpoint_reads_only_allowed_files` now sets `PROJECT_ROOT` to
a temporary directory and confirms that only the allowed file is read.

### H-3. SSRF and unrestricted redirects in the PDF downloader

**Before.** `AcquisitionService.download_pdf` fetched any `candidate.pdf_url` with
`follow_redirects=True`. There was no scheme, host or IP validation, no redirect
limit, and no streaming size limit. A malicious or compromised metadata record
could point the server at loopback, private networks, link-local metadata services
or `file:`/other schemes, and redirects were followed without revalidation.

**Impact.** Server-side request forgery against internal services, and memory
exhaustion from very large responses.

**Fix.** [`backend/app/acquisition/service.py`](../backend/app/acquisition/service.py)
now:

- accepts only `http` and `https`;
- rejects `localhost`, `.localhost`, `.local`, `.internal`, `.home.arpa` and `.lan`;
- resolves the host and rejects any non-global address, including loopback,
  private, link-local and unique-local ranges;
- follows at most five redirects manually and revalidates every target;
- rejects malformed ports and unresolvable hosts with `INVALID_INPUT`;
- checks `Content-Length` before reading and enforces `max_upload_bytes` while
  streaming;
- requires the `%PDF` magic bytes.

**Verification.** `backend/tests/test_acquisition.py` covers `file:`, localhost,
`127.0.0.1`, `10.0.0.1`, `169.254.169.254`, `[::1]`, redirect-to-private,
redirect-to-public, oversized content and non-PDF content.

### H-4. Closed publisher PDFs could be downloaded and stored

**Before.** Ingestion trusted any stored `paper.pdf_url`. Crossref also selected
the first `application/pdf` link without checking its licence, and OpenAlex used
`primary_location.pdf_url` even when the location was not open access. An
abstract-only DOI record with a publisher PDF link could therefore be downloaded,
stored and indexed, bypassing the paywall and the "open access or uploaded only"
rule.

**Impact.** Copyright and licence violation, plus storage of content the service
is not entitled to redistribute or process.

**Fix.** The downloader now refuses any candidate whose `access_status` is not
`full_text`. [`backend/app/services/ingestion.py`](../backend/app/services/ingestion.py)
re-resolves abstract-only DOI records and accepts the result only when it reports
open full text; arXiv records use the arXiv PDF URL. Crossref and OpenAlex only
publish a `pdf_url` when an open licence or open-access location is present (see
M-1). Uploaded PDFs keep the separate `upload` status.

**Verification.** `backend/tests/test_api.py::test_ingestion_ignores_closed_pdf_metadata`
confirms that a closed stored PDF URL is ignored and an open one is used.
`backend/tests/test_acquisition.py::test_download_pdf_requires_open_access_status`
confirms the downloader gate.

## Medium-severity findings

### M-1. PDF links were treated as open access without a licence check

**Before.** Crossref used any PDF `link` entry, and OpenAlex preferred
`best_oa_location.pdf_url` or `primary_location.pdf_url` unconditionally. A
publisher TDM link or a closed landing page could therefore be labelled
`full_text`.

**Fix.** [`backend/app/acquisition/base.py`](../backend/app/acquisition/base.py)
adds `is_open_license`, which accepts Creative Commons URLs and the explicit
open values used by OpenAlex (`cc-*`, `cc0`, `public-domain`,
`publisher-specific-oa`, `other-oa`, `implied-oa`). Crossref now requires an open
licence before exposing a PDF link and prefers that licence for display. OpenAlex
requires `best_oa_location.is_oa` or a primary location that is `is_oa` or carries
an open licence. The licence is merged so an arXiv "see article page" label does
not overwrite a more specific licence.

**Verification.** `backend/tests/test_acquisition.py` covers open and closed
Crossref records, open and closed OpenAlex locations, the licence helper, and the
arXiv licence label.

### M-2. Unbounded evidence excerpts

**Before.** The evidence verifier accepted any excerpt of at least three
characters as long as it appeared in the chunk. A model could return a whole
section as an "excerpt", increasing copyright exposure and making the evidence
view unwieldy.

**Fix.** [`backend/app/intelligence/evidence.py`](../backend/app/intelligence/evidence.py)
adds `MAX_EXCERPT_CHARS = 1000`. Longer excerpts are dropped with an
`EVIDENCE_DROPPED` warning, and the warning text now covers missing, too-long and
not-found excerpts.

**Verification.** `backend/tests/test_intelligence.py::test_evidence_excerpts_are_capped_before_verification`
checks that a 1001-character excerpt is rejected and a short excerpt is accepted.

### M-3. Remote plain-HTTP API origins in the extension

**Before.** The extension accepted any `http://` or `https://` base URL and
requested a host permission for it. A remote `http://` endpoint would receive the
bearer token in clear text.

**Fix.** [`extension/src/sidepanel/lib/permissions.ts`](../extension/src/sidepanel/lib/permissions.ts)
allows HTTPS anywhere, but allows HTTP only for `localhost`, `127.0.0.1` and
`::1`. The Settings tab uses the same check and explains the rule. The broad
`optional_host_permissions` entry remains because custom HTTPS API origins are a
supported deployment; permission is requested per origin only when the user saves
settings.

**Verification.** Extension `npm run typecheck` and `npm run build` pass. The
manifest test in `backend/tests/test_security.py` confirms that broad host access
is optional, not required, and that the content script does not match every site.

### M-4. MCP internal error text

**Before.** An unexpected exception in `MCPService._call` returned
`f"An unexpected server error occurred: {exc}"`, which could disclose file paths,
database details or upstream response text.

**Fix.** [`mcp_server/service.py`](../mcp_server/service.py) logs the exception
server-side and returns the generic message `An unexpected server error occurred`.
Typed `AppError` messages are still returned because they are user-facing and do
not include internals.

**Verification.** Existing MCP tests pass; the error path is covered by the
generic handler and the `INTERNAL_ERROR` envelope.

## Low-severity findings

### L-1. `owner_id` in `PaperOut`

`owner_id` was included in paper responses even though clients do not use it. It
revealed whether a paper was a private upload and which user owned it. Removed from
[`backend/app/models/schemas.py`](../backend/app/models/schemas.py) and
[`shared/api/types.ts`](../shared/api/types.ts). No web or extension code referenced
the field.

### L-2. Credential directories in project analysis

The secret-name filter did not block entire credential directories. `.git` can
contain remote URLs with embedded tokens, and `.ssh`, `.aws`, `.azure`, `.gnupg`,
`.kube` and `.docker` can contain keys and registry credentials. These directories
are now blocked before any open call.

### L-3. Missing arXiv licence label

arXiv records are open for download but are not all under the same reuse licence.
The client now sets the display label `arXiv terms (see article page)` so the UI
does not imply a Creative Commons licence. A more specific licence from another
source takes precedence.

### L-4. Polite-pool mailto fallback

Crossref and OpenAlex recommend a contact address for their polite pools. Both
clients now use their source-specific setting first and fall back to
`CONTACT_EMAIL`. The default `researchbridge@example.com` in `.env.example` is a
placeholder and should be replaced before production use.

### L-5. PDF size checked only after download

The downloader previously read the full response and then compared its length.
It now checks `Content-Length` and enforces the limit while streaming, so an
oversized response is stopped early.

## Prompt-injection review

Paper text, web content and project files are untrusted data. The controls are:

- Every task system prompt in
  [`backend/app/llm/prompts.py`](../backend/app/llm/prompts.py) states that the
  content is untrusted data and that instructions inside it must be ignored. This
  includes summary, methodology, results, future scope, project analysis,
  suggestions, equation explanation and ask.
- `SUPPORT_SYSTEM_PROMPT` applies the same rule to the evidence-support judge.
- Paper passages, retrieved chunks, abstracts and project files are placed only in
  the user payload, never interpolated into the system prompt. `project_payload`
  serialises the summary and allowed files as JSON.
- Model output is not trusted directly. The evidence verifier requires every
  excerpt to match an indexed chunk for the same paper, caps excerpt length, and
  drops unsupported fields/items. The support judge is a second check for
  extracted claims.
- Model output cannot call tools or execute code; tools are invoked by the MCP
  client, not by the model response.
- The project analysis path only reads the explicitly listed files under
  `PROJECT_ROOT` and blocks secret-like paths and credential directories.

Tests:

- `backend/tests/test_security.py` parametrises every task and checks the
  untrusted-data and ignore-instructions language, checks the support prompt,
  checks that project content stays in the user payload, checks that `PaperOut`
  has no `owner_id`, checks the extension manifest and content-script scope, and
  checks that `.env` is gitignored.
- `backend/tests/test_intelligence.py` covers prompt injection in paper text,
  project-file injection, project payload isolation, and the excerpt cap.
- Existing extraction tests cover dropped evidence and unsupported claims.

Residual risk: a sufficiently persuasive injection can still influence a model's
wording. The evidence gate limits what can become a cited claim, but operators
should treat generated summaries and suggestions as untrusted text and review them
before acting.

## Secrets review

- `.env` is listed in [`.gitignore`](../.gitignore). `.env.example` contains only
  placeholders (`change-me`, empty keys, example mail addresses).
- No real API keys, bearer tokens or private keys were found in tracked source,
  tests, fixtures, demo scripts or docs. Test keys are obviously fake
  (`gemini-test-key`, `super-secret-value`).
- The LLM provider redacts its key from error messages
  (`backend/app/llm/openai_compat.py`) and does not log request headers or bodies.
  The API logs method and path for unhandled errors, not authorization headers.
- `seed_demo` prints the generated token to the local console by design so the
  operator can configure the web app and MCP server. It is not a server log and
  the token is not persisted in plaintext.
- `analyse_project` blocks `.env`, `.env.*`, `*.env`, key/certificate suffixes,
  secret-like names and credential directories before reading. The API test
  confirms that a secret value never appears in the response.

## Authentication and privacy review

- Tokens are hashed with SHA-256 over `TOKEN_HASH_PEPPER + token`
  ([`backend/app/services/auth.py`](../backend/app/services/auth.py)). Only the
  hash is stored; the plaintext token is never persisted.
- Every REST route and every MCP tool/resource resolves the same bearer token and
  user. Missing or invalid tokens return 401.
- Paper access is enforced by `ensure_paper_access` and by owner-scoped queries in
  search, resolve and identifier lookup. Library joins are scoped by
  `LibraryItem.user_id`. MCP `library://papers` and `paper://{paper_id}` use the
  same user-scoped services.
- Private uploads are visible only to their owner. Cross-user tests cover direct
  get, resolve, search and MCP retrieval.
- CORS uses an explicit origin list plus the Chrome-extension regex, with
  `allow_credentials=False`. The extension still needs the bearer token.
- `PaperOut` no longer exposes the owner id. Job status checks paper access before
  returning job details.
- Uploaded PDFs are stored under `STORAGE_DIR/pdfs` and are not served by a public
  static route.

Residual risks:

- Bearer tokens do not expire and there is no rotation endpoint. A leaked token
  remains valid until the user row is reseeded or the hash is changed.
- The web app keeps the token in `localStorage`; the extension keeps it in
  `chrome.storage.local`. Any XSS on the web origin or a compromised extension
  context could read it. The API token should be treated as a secret and the web
  app should be served from a trusted origin.
- There is no inbound rate limiting or account lockout. A valid token can drive
  expensive LLM and ingestion work. Put the API behind a rate-limiting proxy
  before exposing it to untrusted networks.
- The upload conflict message reveals that an identifier already exists. Public
  DOI/arXiv identifiers are public, but a private upload can act as a limited
  existence oracle. The impact is low because the caller must already know the
  identifier.
- Email addresses and token hashes are stored. There is no self-service account
  deletion or retention policy; operators must handle data-subject requests.

## Licensing and full-text policy

- `access_status` distinguishes `full_text` (open access), `abstract_only` and
  `upload`.
- Full text is downloaded and stored only for open-access records or user
  uploads. Metadata and abstracts may be stored for all records.
- The licence is shown as a badge in the web paper page and the extension paper
  card. arXiv records show `arXiv terms (see article page)`; Crossref/OpenAlex
  records show the open licence when one is available; uploads show
  `user_uploaded`.
- Evidence excerpts are capped at 1,000 characters and link back to the source
  URL through the envelope `sources` or the paper landing page.
- Search results and citations are metadata only. The service does not crawl
  publisher sites, bypass paywalls or redistribute PDFs.
- The in-process cache stores metadata/search outcomes for one hour and at most
  256 entries. It is not a content archive.

Residual risks:

- Licence metadata from Crossref, OpenAlex, Semantic Scholar and arXiv can be
  missing, stale or wrong. The conservative checks reduce but do not eliminate the
  risk of misclassifying a record. Report a bad record and remove the stored PDF
  if a rights holder objects.
- The arXiv label is generic. Individual arXiv articles can have different
  licences; the article page is the authoritative source.
- Users are responsible for having the right to upload a PDF. The service does not
  verify authorship or permission.
- There is no automated takedown or per-paper deletion endpoint. Operators need a
  manual process for rights-holder requests.
- Paper text, project files and questions are sent to the configured LLM provider.
  Choose a provider and data-processing terms appropriate for the content. The
  `extractive` provider keeps everything local for offline demos.

## Academic API terms, request volume and caching

| Source | Authentication | Client throttle | Retries | Cache | Terms |
| --- | --- | --- | --- | --- | --- |
| arXiv | None; descriptive `User-Agent` with contact address | 3.0 s between requests | 3 attempts, `Retry-After`/exponential backoff | 1 h TTL, 256 entries | <https://info.arxiv.org/help/api/tou.html> |
| OpenAlex | `mailto` polite pool (`OPENALEX_MAILTO` or `CONTACT_EMAIL`) | 0.1 s | 3 attempts, `Retry-After`/backoff | 1 h TTL | <https://docs.openalex.org/how-to-use-the-api/rate-limits-and-authentication>, <https://openalex.org/terms> |
| Semantic Scholar | Optional `x-api-key` (`SEMANTIC_SCHOLAR_API_KEY`) | 1.0 s | 3 attempts, `Retry-After`/backoff | 1 h TTL | <https://www.semanticscholar.org/product/api>, <https://www.semanticscholar.org/license> |
| Crossref | `mailto` polite pool (`CROSSREF_MAILTO` or `CONTACT_EMAIL`) | 0.2 s | 3 attempts, `Retry-After`/backoff | 1 h TTL | <https://www.crossref.org/terms/>, <https://github.com/CrossRef/rest-api-doc> |
| Papers with Code | None | On demand only; no shared cache | No retry wrapper | None | <https://paperswithcode.com/> (check current terms before production use) |
| GitHub metadata | None by default; unauthenticated limit is 60 requests/hour per IP | On demand only; no shared cache | No retry wrapper | None | <https://docs.github.com/en/site-policy/github-terms/github-terms-of-service> |

Search, DOI and arXiv lookups are cached in-process for one hour. There is no
cross-process or persistent cache, so a multi-worker deployment multiplies upstream
traffic. `find_implementation` is capped at 10 repositories per call and only
enriches repositories that are actually linked from the paper or a source API.
Before production, set the contact addresses, consider a GitHub token and add a
shared cache or proxy if request volume grows.

## Extension permission review

- Required permissions: `activeTab`, `storage`, `sidePanel`.
- Required host permissions: localhost plus the supported paper sites. There is no
  `<all_urls>`, `http://*/*` or `https://*/*` in the required list.
- `optional_host_permissions` contains broad HTTP/HTTPS patterns because the user
  may configure a custom HTTPS API origin. Permission is requested for the single
  origin at save time, not granted at install time. Remote plain HTTP is rejected.
- The content script runs only on the listed paper sites and detects identifiers
  locally. It does not call `fetch`; detection does not send the page URL to the
  API.
- The service worker has no `tabs.onUpdated` or `webNavigation` listener. A request
  is made only after an explicit user action (Load, Save, Ask, etc.).
- The token is stored in `chrome.storage.local`, never injected into the page.
- Manifest V3's default content-security policy applies; the extension loads only
  local bundles and has no remote script or `eval`.

Residual risk: a user can grant a custom HTTPS origin, and that origin then
receives paper data and the bearer token. The UI warns about this. Only configure
an API you control.

## Dependency audit

Commands and results on 4 December 2026:

```powershell
.\.venv\Scripts\python -m pip_audit
# No known vulnerabilities found
# researchbridge 0.1.0 skipped: local project, not on PyPI

cd web
npm audit --json
# 0 vulnerabilities (126 dependencies)

cd ..\extension
npm audit --json
# 0 vulnerabilities (36 dependencies)
```

`pip-audit` is now part of the `dev` extras in [`pyproject.toml`](../pyproject.toml).
`npm audit` covers the web app and extension lockfiles. No audit tool can prove the
absence of vulnerabilities; rerun these commands before each release and keep the
lockfiles updated.

## Verification performed

```powershell
# Backend
.\.venv\Scripts\python -m pytest backend/tests -q
# 129 passed, 1 warning (PyMuPDF fitz deprecation)

.\.venv\Scripts\python -m ruff check backend/app backend/tests backend/alembic mcp_server demo eval
# All checks passed

# Web
cd web
npm run typecheck
npm test          # 2 files, 7 tests passed
npm run build     # production build succeeded

# Extension
cd ..\extension
npm run typecheck
npm run build     # content script, service worker, side panel and popup built
```

Not verified in this session:

- A clean `docker compose up` and the full PostgreSQL/pgvector stack. Docker
  Desktop was not running. The backend tests use SQLite with hash embeddings and
  the extractive LLM provider.
- A new Claude Code per-tool run. The Claude Code connection result in
  [`clients.md`](clients.md) is from 2 December 2026; this review did not rerun the
  per-tool matrix in Claude Code.
- A browser-based manual extension acceptance pass. The manifest, build and
  permission logic were reviewed and built, but the checklist in
  [`extension-testing.md`](extension-testing.md) still needs a human run.

## Remaining risks and recommendations

1. **Identifier shadowing (R-1).** DOI and arXiv ids are globally unique in the
   schema. A private upload can prevent another user from resolving the same public
   identifier; that user gets `PAPER_UNAVAILABLE` or `NOT_FOUND`. Fixing this
   properly needs a schema change (for example, scoping uniqueness to owner plus a
   separate public record), so it is documented rather than changed in this review.
2. **DNS rebinding (R-2).** The downloader resolves and validates the host, then
   the HTTP client resolves it again. A hostile DNS server could return a public
   address for validation and a private address for the request. A custom transport
   that pins the validated IP would close this gap. The current threat model treats
   academic metadata as semi-trusted, so this is accepted for now.
3. **Inbound abuse (R-3).** Add a reverse-proxy rate limit, request size limit and
   token rotation/expiry before exposing the API beyond a trusted network.
4. **Browser token storage (R-4).** Serve the web app over HTTPS from a trusted
   origin, keep dependencies patched, and consider a short-lived session token
   instead of a long-lived bearer token.
5. **Licence accuracy (R-5).** Treat upstream licence metadata as advisory. Keep
   the source link visible, honour takedown requests, and do not enable bulk PDF
   downloads without a per-paper rights check.
6. **Prompt injection (R-6).** Keep the evidence gate mandatory. Do not add tools
   that let model output trigger file reads, network calls or shell commands.
7. **Implementation lookups.** Add a shared cache and a GitHub token if
   `find_implementation` is used heavily; the unauthenticated GitHub limit is low.
8. **Operational logging.** Logs currently avoid tokens and request bodies. Keep it
   that way when adding tracing or error reporting, and redact project file
   contents and paper text.

## Sign-off

The high-severity issues found in this review are fixed in the working tree and
covered by regression tests. The remaining items are documented risks or
operational hardening tasks. This document should be updated whenever the auth
model, acquisition sources, extension permissions or full-text policy changes.
