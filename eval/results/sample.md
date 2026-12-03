# ResearchBridge evaluation — sample

- **Run:** `2308493b1a6f48de8b7ba048969306d8`
- **Started:** 2026-12-03T14:04:44.999147+00:00
- **Finished:** 2026-12-03T14:07:48.861288+00:00
- **Papers:** 3
- **Provenance:** gemini / gemini-3.5-flash-lite · prompts: summary=summary.v3:skim, summary_understand=summary.v3:understand, methodology=methodology.v1, results=results.v1, ask=ask.v1, support=evidence_support.v1 · temperature: extraction=0.0, support=0.0
- **Annotations:** **0/3 papers annotated**
- **Gold values present:** metadata=0, methodology=0, results=0, future_scope=0

## Metrics

| Metric | Status | Value | Sample | Notes |
| --- | --- | ---: | --- | --- |
| Search Hit@5 | `partial` | 0.333 | 3/3 queries | At least one known relevant paper in the top 5. |
| Search MRR@5 | `partial` | 0.167 | 3/3 queries | Mean reciprocal rank of the first known relevant paper. |
| Search Hit@5 (partial queries) | `partial` | 0.333 | 3 partial queries | Queries where at least one source failed or a fallback was used. |
| Search MRR@5 (partial queries) | `partial` | 0.167 | 3 partial queries | Partial queries are reported separately and never hidden in the overall mean. |
| Extraction agreement (metadata) | **UNANNOTATED** | — | 0/3 papers | Gold metadata fields are blank; humans must fill them. |
| Extraction agreement (methodology) | **UNANNOTATED** | — | 0/3 papers | Gold methodology fields are blank; humans must fill them. |
| Extraction agreement (results) | **UNANNOTATED** | — | 0/3 papers | Gold headline results are blank; humans must fill them. |
| Extraction agreement (future scope) | **UNANNOTATED** | — | 0/3 papers | Future-scope extraction is not implemented yet; relevance needs a human rating. |
| Extraction agreement (overall) | **UNANNOTATED** | — | 0/3 papers | Aggregate over annotated fields only. |
| Citation support (raw model claims) | `computed` | 91.7% | 33/36 claims | Every model claim before the evidence-support filter. |
| Citation support (after filter) | `computed` | 91.2% | 31/34 claims | Claims that survived excerpt verification and the support judge. |
| MCP tool pass rate | `computed` | 100.0% | 8/8 tools | Every tool called over stdio and validated against the envelope/schema. |

> **Unannotated fields:** gold metadata, methodology, headline results and future-scope statements are empty in `eval/gold_set.json` and `eval/annotation_template.csv`. Metrics that depend on them are marked `UNANNOTATED`; no values were invented. Fill the template, save it as `eval/annotations.csv`, and rerun with `--gold --annotations eval/annotations.csv`.

## Search detail

| Query | K | Hits | Hit@K | MRR | First rank | Status | Notes |
| --- | ---: | ---: | ---: | ---: | ---: | --- | --- |
| attention is all you need transformer | 5 | 0 | 0.000 | 0.000 | — | `partial` | SOURCE_UNAVAILABLE: semanticscholar did not return results: semanticscholar rate limit reached |
| BERT pre-training deep bidirectional transformers | 5 | 1 | 1.000 | 0.500 | 2 | `partial` | SOURCE_UNAVAILABLE: semanticscholar did not return results: semanticscholar rate limit reached |
| retrieval augmented generation knowledge intensive NLP | 5 | 0 | 0.000 | 0.000 | — | `partial` | SOURCE_UNAVAILABLE: semanticscholar did not return results: semanticscholar rate limit reached |

Search provenance: gemini / gemini-3.5-flash-lite · prompts: summary=summary.v3:skim, summary_understand=summary.v3:understand, methodology=methodology.v1, results=results.v1, ask=ask.v1, support=evidence_support.v1 · temperature: extraction=0.0, support=0.0

## Extraction detail

| Paper | Gold status | Overall | Metadata | Methodology | Results | Future scope |
| --- | --- | ---: | ---: | ---: | ---: | ---: |
| demo-transformer | **UNANNOTATED** | — | — | — | — | — |
| demo-bert | **UNANNOTATED** | — | — | — | — | — |
| demo-rag | **UNANNOTATED** | — | — | — | — | — |

Extraction provenance: gemini / gemini-3.5-flash-lite · prompts: summary=summary.v3:skim, summary_understand=summary.v3:understand, methodology=methodology.v1, results=results.v1, ask=ask.v1, support=evidence_support.v1 · temperature: extraction=0.0, support=0.0

## Citation support detail

**Raw model claims:** claims=38; excerpts found=36/38; judged=36; supported=33; judge errors=0.

**After evidence filter:** claims=34; excerpts found=34/34; judged=34; supported=31; judge errors=0.

Filtered-claim failures:

| Claim | Field | Reason |
| --- | --- | --- |
| demo-bert:results:1:metric | metric | judge_rejected |
| demo-bert:results:2:result | result | judge_rejected |
| demo-rag:summary:5:limitations | limitations | judge_rejected |

Citation provenance: gemini / gemini-3.5-flash-lite · prompts: summary=summary.v3:skim, summary_understand=summary.v3:understand, methodology=methodology.v1, results=results.v1, ask=ask.v1, support=evidence_support.v1 · temperature: extraction=0.0, support=0.0

## MCP tool detail

Listed tools: ask_paper, compare_papers, extract_methodology, extract_results, get_paper, read_paper, search_papers, summarize_paper. Missing: none.

| Tool | Response | Schema | Passed | Seconds | Detail |
| --- | --- | --- | --- | ---: | --- |
| search_papers | `ok` | yes | yes | 13.82 |  |
| get_paper | `ok` | yes | yes | 0.025 |  |
| read_paper | `ok` | yes | yes | 0.043 |  |
| summarize_paper | `partial` | yes | yes | 0.031 |  |
| extract_methodology | `ok` | yes | yes | 0.033 |  |
| extract_results | `ok` | yes | yes | 0.025 |  |
| ask_paper | `ok` | yes | yes | 19.723 |  |
| compare_papers | `partial` | yes | yes | 0.062 |  |

MCP provenance: gemini / gemini-3.5-flash-lite · prompts: summary=summary.v3:skim, summary_understand=summary.v3:understand, methodology=methodology.v1, results=results.v1, ask=ask.v1, support=evidence_support.v1 · temperature: extraction=0.0, support=0.0
