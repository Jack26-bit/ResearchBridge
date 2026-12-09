# ResearchBridge Evaluation Report

Last updated: 9 December 2026.

## 1. Automated sample evaluation (`eval.harness --sample`)

- **Run ID:** `d83a8d484d084584a6aeb0f509fb51b6`
- **Timestamp:** `2026-12-08T22:53:43Z` – `2026-12-08T22:54:26Z`
- **Papers (3):** `1706.03762` (Transformer), `1810.04805` (BERT), `2005.11401` (RAG)
- **Fixture:** SQLite + `EMBEDDING_PROVIDER=hash` + `LLM_PROVIDER=extractive` (`extractive-v1`)
- **Prompts:** `summary=summary.v3:skim`, `summary_understand=summary.v3:understand`, `methodology=methodology.v1`, `results=results.v1`, `ask=ask.v1`, `support=evidence_support.v2` (`temperature=0.0`)

### Results summary

| Metric | Status | Value | Sample | Notes |
| --- | --- | --- | --- | --- |
| Search Hit@5 | `partial` | 0.333 | 3/3 queries | 2 queries partial (`SOURCE_UNAVAILABLE`: Semantic Scholar 429) |
| Search MRR@5 | `partial` | 0.167 | 3/3 queries | — |
| Extraction agreement (metadata) | **UNANNOTATED** | — | 0/3 papers | Gold metadata fields are blank |
| Extraction agreement (methodology) | **UNANNOTATED** | — | 0/3 papers | Gold methodology fields are blank |
| Extraction agreement (results) | **UNANNOTATED** | — | 0/3 papers | Gold results fields are blank |
| Future-scope recall | **UNANNOTATED** | — | 0/0 gold statements | Gold statements and human relevance ratings are blank |
| Citation support (raw model claims) | `computed` | 100.0% | 38/38 claims | Extractive provider (`extractive-v1`) |
| Citation support (after filter) | `computed` | 100.0% | 38/38 claims | Zero failures after filtering |
| MCP tool pass rate | `computed` | 100.0% | 8/8 tools | Over stdio; all 15 tools listed, none missing |

Full raw output: [`eval/results/sample.md`](../eval/results/sample.md) and [`eval/results/sample.json`](../eval/results/sample.json).

### Observations & failure analysis

- **Semantic Scholar rate limiting:** Two of the three search queries hit HTTP 429 on Semantic Scholar and returned `SOURCE_UNAVAILABLE` warnings while still returning results from arXiv, OpenAlex, and Crossref.
- **Future scope on BERT (`1810.04805`):** Extractive future-scope extraction returned 0 items with `NO_FUTURE_SCOPE`, which is expected when no explicit future-work sentence is matched by the deterministic extractive provider.
- **Prior Gemini run (3 Dec 2026, `eval/results/sample.md`):** On `gemini-3.5-flash-lite`, raw citation support was 89.2% (33/37) and after-filter support was 86.4% (38/44), with 6 claims rejected by the support judge (`demo-bert:results` and `demo-rag:results`).

## 2. What humans still need to fill in

1. **Gold annotations (`eval/annotations.csv`):** Copy `eval/annotation_template.csv` to `eval/annotations.csv`, fill metadata, methodology, up to 3 headline results, and up to 3 future-scope statements (with 1–5 `future_scope_N_relevance` ratings) from the 30 papers in `eval/gold_set.json`. Then run:
   ```powershell
   .\.venv\Scripts\python.exe -m eval.harness --gold --annotations eval/annotations.csv
   ```
2. **Human citation review (`eval/human_review.csv`):** Run `python -m eval.human_review` to sample claims, fill `human_verdict` (`supported` / `unsupported`), and score judge-human agreement with `python -m eval.human_review --score`.

## 3. Controlled experiment kit (Docs 9.3)

The controlled-experiment kit is in [`eval/experiment/`](../eval/experiment/README.md):
- Task set: [`eval/experiment/tasks.json`](../eval/experiment/tasks.json) (4 tasks covering architecture selection, RAG chunking, attention complexity, and grounded project improvement).
- Scoring rubric: [`eval/experiment/rubric.md`](../eval/experiment/rubric.md) (time, factual accuracy 0–3, citation correctness 0–3, decision quality 1–5).
- Recording & blind-review CLI: [`eval/experiment/record.py`](../eval/experiment/record.py) (`log`, `export-blind`, `summarize`).
- **Status:** `UNANNOTATED` — awaiting human participants and blind reviewers to run both `ordinary_web` and `researchbridge` conditions.
