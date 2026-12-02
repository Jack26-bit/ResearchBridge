# ResearchBridge evaluation — sample

- **Run:** `f72608fd8dd8484fbd17f6d37d59fd3f`
- **Started:** 2026-12-02T18:24:32.814205+00:00
- **Finished:** 2026-12-02T18:26:00.199134+00:00
- **Papers:** 3
- **Provenance:** gemini / gemini-3.5-flash-lite · prompts: summary=summary.v3:skim, summary_understand=summary.v3:understand, methodology=methodology.v1, results=results.v1, ask=ask.v1, support=evidence_support.v1 · temperature: extraction=0.0, support=0.0
- **Annotations:** **0/3 papers annotated**
- **Gold values present:** metadata=0, methodology=0, results=0, future_scope=0

## Metrics

| Metric | Status | Value | Sample | Notes |
| --- | --- | ---: | --- | --- |
| Search Precision@10 | `partial` | 0.033 | 3/3 queries | Known relevant papers per query. |
| Search Recall@10 | `partial` | 0.333 | 3/3 queries | Known relevant papers per query. |
| Extraction agreement (metadata) | **UNANNOTATED** | — | 0/3 papers | Gold metadata fields are blank; humans must fill them. |
| Extraction agreement (methodology) | **UNANNOTATED** | — | 0/3 papers | Gold methodology fields are blank; humans must fill them. |
| Extraction agreement (results) | **UNANNOTATED** | — | 0/3 papers | Gold headline results are blank; humans must fill them. |
| Extraction agreement (future scope) | **UNANNOTATED** | — | 0/3 papers | Future-scope extraction is not implemented yet; relevance needs a human rating. |
| Extraction agreement (overall) | **UNANNOTATED** | — | 0/3 papers | Aggregate over annotated fields only. |
| Citation support rate | `computed` | 85.7% | 30/35 claims | Excerpt exists in its cited chunk and the support judge accepts the claim. |
| MCP tool pass rate | `computed` | 100.0% | 8/8 tools | Every tool called over stdio and validated against the envelope/schema. |

> **Unannotated fields:** gold metadata, methodology, headline results and future-scope statements are empty in `eval/gold_set.json` and `eval/annotation_template.csv`. Metrics that depend on them are marked `UNANNOTATED`; no values were invented. Fill the template, save it as `eval/annotations.csv`, and rerun with `--gold --annotations eval/annotations.csv`.

## Search detail

| Query | K | Hits | P@K | R@K | Status | Notes |
| --- | ---: | ---: | ---: | ---: | --- | --- |
| attention is all you need transformer | 10 | 0 | 0.000 | 0.000 | `partial` | SOURCE_UNAVAILABLE: semanticscholar did not return results: semanticscholar rate limit reached |
| BERT pre-training deep bidirectional transformers | 10 | 1 | 0.100 | 1.000 | `partial` | SOURCE_UNAVAILABLE: semanticscholar did not return results: semanticscholar rate limit reached |
| retrieval augmented generation knowledge intensive NLP | 10 | 0 | 0.000 | 0.000 | `partial` | SOURCE_UNAVAILABLE: semanticscholar did not return results: semanticscholar rate limit reached |

Search provenance: gemini / gemini-3.5-flash-lite · prompts: summary=summary.v3:skim, summary_understand=summary.v3:understand, methodology=methodology.v1, results=results.v1, ask=ask.v1, support=evidence_support.v1 · temperature: extraction=0.0, support=0.0

## Extraction detail

| Paper | Gold status | Overall | Metadata | Methodology | Results | Future scope |
| --- | --- | ---: | ---: | ---: | ---: | ---: |
| demo-transformer | **UNANNOTATED** | — | — | — | — | — |
| demo-bert | **UNANNOTATED** | — | — | — | — | — |
| demo-rag | **UNANNOTATED** | — | — | — | — | — |

Extraction provenance: gemini / gemini-3.5-flash-lite · prompts: summary=summary.v3:skim, summary_understand=summary.v3:understand, methodology=methodology.v1, results=results.v1, ask=ask.v1, support=evidence_support.v1 · temperature: extraction=0.0, support=0.0

## Citation support detail

Claims: 35; excerpts found: 35/35; judged: 35; supported: 30; judge errors: 0.

| Claim | Field | Reason |
| --- | --- | --- |
| demo-rag:results:0:dataset | dataset | judge_rejected |
| demo-rag:results:1:dataset | dataset | judge_rejected |
| demo-rag:results:4:result | result | judge_rejected |
| demo-rag:results:5:result | result | judge_rejected |
| demo-rag:results:6:result | result | judge_rejected |

Citation provenance: gemini / gemini-3.5-flash-lite · prompts: summary=summary.v3:skim, summary_understand=summary.v3:understand, methodology=methodology.v1, results=results.v1, ask=ask.v1, support=evidence_support.v1 · temperature: extraction=0.0, support=0.0

## MCP tool detail

Listed tools: ask_paper, compare_papers, extract_methodology, extract_results, get_paper, read_paper, search_papers, summarize_paper. Missing: none.

| Tool | Response | Schema | Passed | Seconds | Detail |
| --- | --- | --- | --- | ---: | --- |
| search_papers | `ok` | yes | yes | 15.081 |  |
| get_paper | `ok` | yes | yes | 0.042 |  |
| read_paper | `ok` | yes | yes | 0.035 |  |
| summarize_paper | `partial` | yes | yes | 0.049 |  |
| extract_methodology | `ok` | yes | yes | 0.043 |  |
| extract_results | `ok` | yes | yes | 0.047 |  |
| ask_paper | `ok` | yes | yes | 18.842 |  |
| compare_papers | `partial` | yes | yes | 0.061 |  |

MCP provenance: gemini / gemini-3.5-flash-lite · prompts: summary=summary.v3:skim, summary_understand=summary.v3:understand, methodology=methodology.v1, results=results.v1, ask=ask.v1, support=evidence_support.v1 · temperature: extraction=0.0, support=0.0
