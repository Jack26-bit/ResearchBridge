# ResearchBridge evaluation — sample

- **Run:** `f496a252f86c43fe8162767c630b37e6`
- **Started:** 2026-12-03T13:57:39.064797+00:00
- **Finished:** 2026-12-03T13:59:34.420855+00:00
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
| Citation support rate | `computed` | 88.6% | 31/35 claims | Excerpt exists in its cited chunk and the support judge accepts the claim. |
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

Claims: 35; excerpts found: 35/35; judged: 35; supported: 31; judge errors: 0.

| Claim | Field | Reason |
| --- | --- | --- |
| demo-rag:results:1:dataset | dataset | judge_rejected |
| demo-rag:results:4:result | result | judge_rejected |
| demo-rag:results:5:result | result | judge_rejected |
| demo-rag:results:6:result | result | judge_rejected |

Citation provenance: gemini / gemini-3.5-flash-lite · prompts: summary=summary.v3:skim, summary_understand=summary.v3:understand, methodology=methodology.v1, results=results.v1, ask=ask.v1, support=evidence_support.v1 · temperature: extraction=0.0, support=0.0

## MCP tool detail

Listed tools: ask_paper, compare_papers, extract_methodology, extract_results, get_paper, read_paper, search_papers, summarize_paper. Missing: none.

| Tool | Response | Schema | Passed | Seconds | Detail |
| --- | --- | --- | --- | ---: | --- |
| search_papers | `ok` | yes | yes | 12.854 |  |
| get_paper | `ok` | yes | yes | 0.009 |  |
| read_paper | `ok` | yes | yes | 0.013 |  |
| summarize_paper | `partial` | yes | yes | 0.011 |  |
| extract_methodology | `ok` | yes | yes | 0.01 |  |
| extract_results | `ok` | yes | yes | 0.009 |  |
| ask_paper | `ok` | yes | yes | 38.819 |  |
| compare_papers | `partial` | yes | yes | 0.026 |  |

MCP provenance: gemini / gemini-3.5-flash-lite · prompts: summary=summary.v3:skim, summary_understand=summary.v3:understand, methodology=methodology.v1, results=results.v1, ask=ask.v1, support=evidence_support.v1 · temperature: extraction=0.0, support=0.0
