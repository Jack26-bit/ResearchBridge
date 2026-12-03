# ResearchBridge evaluation harness

This directory implements the evaluation plan in docs section 9 and Prompt 7.
It measures the live search, extraction, citation-verification and MCP tool
paths, writes JSON plus a Markdown table, and records the model, prompt
versions and temperature with every result.

## What is here

| Path | Purpose |
| --- | --- |
| `gold_set.json` | 30 seed papers across computer vision, remote sensing, NLP and robotics, plus 12 search queries with known relevant papers. All annotation values are `null`. |
| `annotation_template.csv` | Blank human annotation sheet for metadata, methodology, headline results and future-scope statements. |
| `sample.json` | The three demo papers used by `demo/mcp_demo.py`; annotations are null. |
| `metrics.py` | Pure Hit@5, MRR, extraction-agreement and future-scope agreement functions. |
| `annotations.py` | Loads the CSV template and overlays filled values onto the gold manifest. |
| `citation.py` | Independently checks that every excerpt exists in its cited chunk and that the support judge accepts the claim. |
| `mcp_suite.py` | Starts `python -m mcp_server.server`, calls every tool and validates the envelope/schema. |
| `harness.py` | CLI that runs the selected metrics and writes `eval/results/<name>.json` and `.md`. |
| `report.py` | Renders the Markdown metrics table and detail sections. |

The 30 seed titles were verified through the arXiv API on 2026-12-02. The
`seed` block is identity data only. It is **not** an annotation and must not be
copied into the annotation fields.

## Quick start

Prerequisites: PostgreSQL with pgvector, migrations applied, the demo user
seeded, and the three demo papers ingested.

```powershell
# From the repository root
docker compose up -d db
cd backend
..\.venv\Scripts\alembic.exe upgrade head
cd ..
.\.venv\Scripts\python.exe -m app.scripts.seed_demo
.\.venv\Scripts\python.exe demo\ingest_demo.py
```

Then run the three-paper sample:

```powershell
.\.venv\Scripts\python.exe -m eval.harness --sample
```

This prints the metrics table and writes:

- `eval/results/sample.json`
- `eval/results/sample.md`

Useful flags:

```text
--gold                 use eval/gold_set.json instead of the sample
--annotations PATH     overlay a filled CSV (e.g. eval/annotations.csv)
--refresh              delete cached extractions for the selected papers first
--k N                  override K for every search query
--skip-search          skip live search
--skip-extraction      skip extraction calls (citation/MCP can still use cache)
--skip-citation        skip citation re-checks
--skip-mcp             skip the MCP stdio session
--no-support-judge     only check excerpt existence
--fail-on-error        exit 1 when a requested metric could not run
```

The harness needs `RESEARCHBRIDGE_API_TOKEN` for the MCP session. It uses the
same `.env` as the backend. Never commit `.env`.

## Gold annotations

All annotation values are empty on purpose. No paper metadata, methodology,
result or future-scope statement has been inferred or invented.

To annotate:

1. Copy `annotation_template.csv` to `annotations.csv`.
2. Fill cells from the papers themselves. Use `;` between authors. Leave a
   cell blank when the paper does not report it.
3. Add up to three headline results and three future-scope statements per
   paper, with a human relevance rating from 1 to 5 for each statement.
4. Run:

   ```powershell
   .\.venv\Scripts\python.exe -m eval.harness --gold --annotations eval/annotations.csv
   ```

The harness overlays only non-empty cells. Blank cells stay unannotated. The
gold metrics are computed only over annotated values; anything else is
reported as `UNANNOTATED`.

Future-scope extraction runs for every paper with the `future_scope.v1`
prompt (limitations included). When future-scope statements are annotated,
the harness reports recall and a per-statement match. The human relevance
rating from `future_scope_N_relevance` is shown in its own column; until a
human fills it, it stays `UNANNOTATED`.

## Metrics

- **Search Hit@5 / MRR@5** — mean over the 12 gold queries (and the 3 sample
  queries). Hit@5 is 1 when at least one known relevant paper appears in the
  top five; MRR is the reciprocal rank of the first relevant paper. Queries
  with a failed source or a Semantic Scholar fallback are reported as partial
  queries separately, so they are visible rather than hidden in the mean.
  When Semantic Scholar is rate limited and no other source returned a
  candidate, the acquisition layer retries through OpenAlex, arXiv or Crossref
  and records a `SOURCE_FALLBACK` warning.
- **Extraction agreement** — one-to-one matching between gold values and live
  extracted values, compared per area (metadata, methodology, results) and
  overall. Matching normalises case, punctuation and whitespace and uses a
  similarity threshold; numeric values are compared exactly.
- **Future-scope recall and relevance** — gold future-scope statements are
  matched one-to-one against verified extracted items. The report shows recall,
  a per-paper relevance column and an item table with type, confidence, gold
  match and the human relevance rating. With no gold statements the metric is
  `UNANNOTATED`; when extraction did not run for an annotated paper it is
  `NOT AVAILABLE`.
- **Citation support (raw model claims and after filter)** — the harness
  reports the support rate twice: once for every found claim returned by the
  model before the evidence-support filter, and once for the claims that
  survived excerpt verification and the support judge. The judge uses
  `evidence_support.v2` at temperature `0.0`.
- **Human review agreement** — `python -m eval.human_review` samples up to 30
  claims from the latest result into `eval/human_review.csv` with the claim,
  excerpt, judge verdict and a blank `human_verdict`. After a human fills that
  column, `python -m eval.human_review --score` writes
  `eval/results/human_review.json` with agreement, Cohen's kappa and judge
  precision/recall.
- **MCP tool pass rate** — every tool is called over a real stdio MCP session.
  A call passes when the response is a valid envelope, the tool-specific data
  validates, and the status is `ok` or `partial`.

Every metric object in JSON includes a `provenance` block with the provider,
model, prompt versions, extraction/support temperatures, embedding model and
chunking settings. Per-paper extraction provenance is recorded as well.

## CI

`.github/workflows/eval.yml` runs on every push and pull request. It lints and
tests the backend, then starts a pgvector Postgres service, migrates, seeds a CI
demo user, ingests the three demo papers, runs the sample with the deterministic
`extractive` provider and uploads `eval/results/ci.json` and `ci.md`. No model
key is used in this workflow.

`.github/workflows/eval-live.yml` is manual only (`workflow_dispatch`). It runs
the sample or gold set against Gemini and reads `GEMINI_API_KEY` (and optional
`SEMANTIC_SCHOLAR_API_KEY`) from repository secrets. It never runs on push, and
no secret is printed or written to the results.

## Result statuses

- `computed` — the metric ran over the required data.
- `partial` — the metric ran with warnings, dropped claims or judge errors.
- `unannotated` — the gold fields needed for this metric are empty.
- `not_run` — the metric was skipped or its source failed.
- `not_available` — extraction did not produce a result for an annotated paper.
