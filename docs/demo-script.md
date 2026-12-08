# ResearchBridge demo script

This script walks a new teammate through the end-to-end demo: save a paper from
the Chrome extension, use the MCP server from Claude Code to search, compare,
extract future scope and produce grounded project suggestions, then verify the
same data in the web app.

The demo takes about 15-20 minutes on a warm machine. The first ingestion can
take longer because the embedding model and PDF are downloaded.

> Status: this script is written to be reproducible. The 4 December 2026 build
> verified the same tool calls through OpenCode and the Antigravity CLI, and
> verified the Claude Code connection, but did not rerun the Claude Code
> per-tool matrix. See [`spec-status.md`](spec-status.md) for the exact test
> status. Treat the JSON below as the expected shape, not as captured output.

## 1. Prerequisites

- Docker Desktop with Compose
- Python 3.11+ and Node.js 20.19+
- Chrome (or another Chromium browser that supports side panels)
- Claude Code with MCP support
- A configured `.env` with `DEMO_API_TOKEN`, `RESEARCHBRIDGE_API_TOKEN` and
  `TOKEN_HASH_PEPPER` set to the same long random values
- `LLM_PROVIDER=extractive` for a fully offline demo, or a configured Gemini /
  OpenAI-compatible provider for richer extraction

Start the database and API:

```powershell
docker compose up -d db
.\.venv\Scripts\python.exe -m alembic -c backend\alembic.ini upgrade head
.\.venv\Scripts\python.exe -m app.scripts.seed_demo
.\.venv\Scripts\uvicorn.exe app.main:app --app-dir backend --reload
```

`seed_demo` prints the API token. Keep it in `.env` as
`RESEARCHBRIDGE_API_TOKEN`; do not commit it.

Start the web app in a second terminal:

```powershell
cd web
npm install
npm run dev
```

Build and load the extension:

```powershell
cd extension
npm install
npm run build
```

Open `chrome://extensions`, enable **Developer mode**, choose **Load unpacked**
and select `extension/dist`. Open the side panel, go to **Settings**, enter
`http://localhost:8000` and the token from `seed_demo`, then click
**Save and test connection**.

Configure the MCP server for Claude Code:

```powershell
claude mcp add researchbridge "C:\path\to\ResearchBridge\scripts\run_mcp_server.cmd"
claude mcp list
```

The expected result is `researchbridge: ... - Connected`. The full client
configuration for Claude Code, OpenCode and Antigravity is in
[`clients.md`](clients.md).

## 2. Save a paper from the Chrome extension

1. Open <https://arxiv.org/abs/1706.03762>.
2. Click the ResearchBridge toolbar icon and choose **Open side panel**.
3. Confirm the card shows the arXiv badge, the title "Attention Is All You
   Need", the authors and a PDF link.
4. Click **Save to library**. Approve any ingestion wait.
5. Open the web app at <http://localhost:5173>, go to **Library**, and confirm
   the paper appears.

Expected extension result:

- The header badge changes to **Token set** after Settings is saved.
- The paper card shows `arXiv`, `Full text` and `arXiv terms (see article page)`.
- **Save to library** reports that the paper was saved. If indexing is still
  running, the response is `partial` with a `job_id` and a retry hint.
- The library row shows the paper with its evidence-first paper card.

Expected API shape for the save/resolve step:

```json
{
  "status": "ok",
  "data": {
    "id": "<paper-uuid>",
    "title": "Attention Is All You Need",
    "arxiv_id": "1706.03762",
    "source": "arxiv",
    "access_status": "full_text",
    "license": "arXiv terms (see article page)"
  },
  "sources": [
    {
      "paper_id": "<paper-uuid>",
      "title": "Attention Is All You Need",
      "url": "https://arxiv.org/abs/1706.03762"
    }
  ],
  "warnings": [],
  "error": null
}
```

If the response is `partial`, wait for the `retry_after_seconds` value and call
the same tool again. The paper is not ready until `status` is `ok`.

## 3. Search for five papers on a topic in Claude Code

Open Claude Code in the repository root and send:

```text
Use the researchbridge MCP server. Search for five papers on
retrieval-augmented generation for large language models. Use search_papers
with limit 5. Return the title, year, source and paper_id for each result.
If a source is unavailable, say which warning was returned instead of inventing
a paper.
```

Expected tool call: `search_papers({"query": "retrieval-augmented generation
for large language models", "limit": 5})`.

Expected envelope:

```json
{
  "status": "ok",
  "data": {
    "query": "retrieval-augmented generation for large language models",
    "results": [
      {
        "paper_id": "<uuid>",
        "title": "<paper title>",
        "authors": ["<author>"],
        "year": 2020,
        "venue": "<venue or null>",
        "abstract_snippet": "<up to 320 characters>",
        "link": "https://...",
        "source": "arxiv | openalex | semanticscholar | crossref",
        "doi": "<doi or null>",
        "arxiv_id": "<arxiv id or null>"
      }
    ]
  },
  "sources": [
    {"paper_id": "<uuid>", "title": "<paper title>", "url": "https://..."}
  ],
  "warnings": [],
  "error": null
}
```

Expected result: five distinct papers, or fewer if an upstream source is
rate-limited. A `SOURCE_UNAVAILABLE` warning is acceptable and does not fail the
demo. A `PAPER_UNAVAILABLE` warning means an identifier is held by a private
upload; choose another result rather than trying to read that paper.

## 4. Compare the five papers

Use the five `paper_id` values from the search result:

```text
Use compare_papers with these five paper IDs:
<id-1>, <id-2>, <id-3>, <id-4>, <id-5>.
Compare them on problem, method, dataset, metrics and results.
For every found cell, keep the evidence excerpt and section. For missing
information, return not_reported rather than guessing.
```

Expected tool call: `compare_papers({"paper_ids": ["<id-1>", "..."]})`.

Expected envelope shape:

```json
{
  "status": "ok",
  "data": {
    "papers": ["<id-1>", "<id-2>", "<id-3>", "<id-4>", "<id-5>"],
    "aspects": ["problem", "method", "dataset", "metrics", "results"],
    "cells": {
      "<id-1>": {
        "problem": {
          "status": "found",
          "value": "<extracted statement>",
          "evidence": [
            {
              "paper_id": "<id-1>",
              "chunk_id": "<chunk-uuid>",
              "section": "abstract",
              "page": 1,
              "excerpt": "<short excerpt from the paper>",
              "provenance": "published",
              "confidence": "high"
            }
          ]
        },
        "dataset": {
          "status": "not_reported",
          "value": null,
          "evidence": []
        }
      }
    },
    "summary": "<comparison summary>",
    "summary_provenance": "ai_suggested",
    "summary_evidence": ["<evidence objects>"]
  },
  "sources": ["<one source ref per paper>"],
  "warnings": [],
  "error": null
}
```

What to check:

- Every `found` cell has a non-empty `value` and at least one `evidence` item.
- Every `not_reported` cell has `value: null` and no evidence.
- The summary is marked `ai_suggested`; it is a synthesis, not a published claim.
- The `sources` array has one entry per paper.

## 5. Extract future scope

```text
Use extract_future_scope on the same five papers with include_limitations=true.
Group the results by paper. Separate explicit future work, limitations and open
problems. Keep the evidence excerpt for each item, and do not add items that are
not supported by the paper text.
```

Expected tool call: `extract_future_scope({"paper_id": "<id>",
"include_limitations": true})` for each paper.

Expected item shape:

```json
{
  "status": "ok",
  "data": {
    "paper_id": "<id>",
    "include_limitations": true,
    "items": [
      {
        "text": "<future-scope statement>",
        "type": "explicit_future_work | limitation | open_problem",
        "evidence": [
          {
            "paper_id": "<id>",
            "chunk_id": "<chunk-uuid>",
            "section": "conclusion",
            "page": 9,
            "excerpt": "<short excerpt>",
            "provenance": "published",
            "confidence": "high"
          }
        ],
        "confidence": "high",
        "provenance": "published"
      }
    ]
  },
  "sources": [{"paper_id": "<id>", "title": "<title>", "url": "https://..."}],
  "warnings": [],
  "error": null
}
```

If a paper has no verified future scope, the tool returns an empty `items` list
with a `NO_FUTURE_SCOPE` warning. That is a valid result; do not ask the model to
invent one.

## 6. Analyse the sample project and get grounded suggestions

```text
Use analyse_project on the sample project. Pass this summary:
"A small PyTorch satellite image classification project. It fine-tunes a
ResNet-18 on 64x64 land-use patches and reports validation accuracy. The README
lists missing augmentation, a missing held-out test split and a missing
inference export."

Allow only these files:
demo/sample_project/README.md
demo/sample_project/requirements.txt
demo/sample_project/config.json
demo/sample_project/src/data.py
demo/sample_project/src/model.py
demo/sample_project/src/train.py
demo/sample_project/src/evaluate.py

Then call suggest_improvements with the returned project_context, the five paper
IDs, and max_items 5. For each suggestion, show the authors' statement, the
proposed change, the project fact, the benefit, the effort and the related paper.
Keep the evidence for the future-scope item.
```

Expected project analysis shape:

```json
{
  "status": "ok",
  "data": {
    "summary": "<echoed summary>",
    "stack": ["Python", "PyTorch", "torchvision", "Pillow", "scikit-learn"],
    "task_type": "image classification",
    "existing_methods": ["ResNet-18", "fine-tuning"],
    "apparent_gaps": ["missing data augmentation", "..."],
    "files_read": [
      {
        "path": "demo/sample_project/README.md",
        "bytes": 1571,
        "reason": "explicitly listed by the user"
      }
    ],
    "files_skipped": [],
    "read_policy": "Reads only the project summary and the text files explicitly listed by the user. Never reads .env files, key files, credentials or secret-like paths.",
    "provenance": "ai_suggested"
  },
  "sources": [],
  "warnings": [],
  "error": null
}
```

Expected suggestion shape:

```json
{
  "status": "ok",
  "data": {
    "project_summary": "<project summary>",
    "suggestions": [
      {
        "suggestion": "<concrete change for this project>",
        "authors_statement": "<what the paper says>",
        "future_scope": {
          "text": "<paper future-scope item>",
          "type": "explicit_future_work | limitation | open_problem",
          "evidence": ["<evidence objects>"],
          "confidence": "high",
          "provenance": "published"
        },
        "project_fact": "<fact from the analysed project>",
        "benefit": "<expected benefit>",
        "effort": "small | medium | large",
        "related_papers": [
          {"paper_id": "<id>", "title": "<title>", "url": "https://..."}
        ],
        "provenance": "ai_suggested"
      }
    ]
  },
  "sources": ["<paper source refs>"],
  "warnings": [],
  "error": null
}
```

What to check:

- Every suggestion has a `future_scope.evidence` item that appears in the paper.
- Every suggestion has a `project_fact` that appears in one of the allowed files.
- The suggestion itself is marked `ai_suggested`; it is not attributed to the
  paper authors.
- No `.env`, key file or credential path appears in `files_read`.
- If the LLM provider is `extractive`, some fields may be `not_reported` or the
  suggestion count may be zero. That is expected for the offline provider; use a
  configured provider for a richer demo.

## 7. Verify in the redesigned web app

1. Open <http://localhost:5173> to see the Landing page evidence-trail demonstration, then open **Library**.
2. Toggle between **Catalogue cards** and **List** view, and confirm the saved Transformer paper shows its mono call number (`arXiv:1706.03762`) and `Full text` / `arXiv terms (see article page)`.
3. Open the saved Transformer paper. Confirm the three-column layout: sticky **Section rail** on the left, reading column in the middle, and **Marginalia** sidenotes on the right (with **View in paper** opening the slide-in Source Drawer).
4. Confirm all eight tabs render: **Summary**, **Methodology**, **Results**, **Future scope**, **Ask**, **Citations**, **Code**, and **Equations**.
5. Confirm every claim displays its provenance mark (`■ Published` vs `□ AI suggested`) and evidence excerpt/section/page.
6. Open **Compare**, select the demo papers, and confirm the booktabs matrix (`—` em-dash for `not_reported`), AI-suggested **Key differences**, and merged future scope match the MCP result.
7. Open **Project** (`/project`), run `analyse_project` on `demo/sample_project`, and verify `read_policy`, `files_read`, and grounded suggestions (separating `■ Published` author statements from `□ AI suggested` changes).
8. Open **Research gaps** (`/research-gaps`) and **Connect** (`/connect`) to copy client configs.

## 8. Optional CLI demo

The repository also has a scripted MCP demo that does not need Claude Code:

```powershell
.\.venv\Scripts\python.exe demo\ingest_demo.py
.\.venv\Scripts\python.exe demo\mcp_demo.py
.\.venv\Scripts\python.exe demo\project_demo.py
```

`ingest_demo.py` resolves and indexes arXiv `1706.03762`, `1810.04805` and
`2005.11401`. `mcp_demo.py` calls search, resolve, summary and compare.
`project_demo.py` extracts future scope, analyses `demo/sample_project` from an
explicit allowlist and prints grounded suggestions. Use this path when a live
Claude Code session is not available.

## 9. Troubleshooting

| Symptom | Check |
| --- | --- |
| Extension says **No token** | Save the token in the side-panel Settings tab. The token is stored in `chrome.storage.local`, not the page. |
| Extension cannot reach the API | The default is `http://localhost:8000`. A custom origin must be HTTPS (plain HTTP is allowed only for localhost/127.0.0.1). Approve the optional origin permission if Chrome prompts. |
| CORS error in the web app | Add the web origin to `CORS_ORIGINS`; the default allows ports 5173 and 4173 on localhost. |
| MCP server says `NOT_FOUND` for a paper | Run `seed_demo`, check `RESEARCHBRIDGE_API_TOKEN`, and make sure the API is running. |
| `partial` with a `job_id` | Ingestion is still running. Wait `retry_after_seconds` and repeat the same call. |
| `ABSTRACT_ONLY` | The paper has no open-access PDF. Metadata and abstract are still usable; do not expect section-level evidence. |
| `SOURCE_UNAVAILABLE` | One academic API was rate-limited or unreachable. Retry later or use another source; the envelope remains `ok`. |
| `PAPER_UNAVAILABLE` | A private upload holds the identifier. Pick another search result; do not try to read the private paper. |
| Empty future scope | The extractive provider or the paper text may not contain a verified statement. Use `include_limitations=true` or a configured LLM provider. |
| Docker not running | Start Docker Desktop and rerun `docker compose up -d db`. The backend tests can run on SQLite without Docker. |

## 10. Reset the demo

```powershell
docker compose down
docker compose up -d db
.\.venv\Scripts\python.exe -m alembic -c backend\alembic.ini upgrade head
.\.venv\Scripts\python.exe -m app.scripts.seed_demo
```

Do not use `docker compose down -v` unless you intend to delete the database
volume and all indexed papers. Rebuild the extension with `npm run build` after
changing extension code, then click **Reload** on `chrome://extensions`.
