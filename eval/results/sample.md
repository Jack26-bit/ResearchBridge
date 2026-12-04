# ResearchBridge evaluation — sample

- **Run:** `111a775886ae4033962ae27a97d20753`
- **Started:** 2026-12-03T14:38:07.368783+00:00
- **Finished:** 2026-12-03T14:42:38.254872+00:00
- **Papers:** 3
- **Provenance:** gemini / gemini-3.5-flash-lite · prompts: summary=summary.v3:skim, summary_understand=summary.v3:understand, methodology=methodology.v1, results=results.v1, ask=ask.v1, support=evidence_support.v2 · temperature: extraction=0.0, support=0.0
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
| Future-scope recall | **UNANNOTATED** | — | 0/0 gold statements | Recall against gold statements; the human relevance rating has its own column. |
| Extraction agreement (overall) | **UNANNOTATED** | — | 0/3 papers | Aggregate over annotated fields only. |
| Citation support (raw model claims) | `partial` | 89.2% | 33/37 claims | Every model claim before the evidence-support filter. |
| Citation support (after filter) | `computed` | 86.4% | 38/44 claims | Claims that survived excerpt verification and the support judge. |
| MCP tool pass rate | `computed` | 100.0% | 8/8 tools | Every tool called over stdio and validated against the envelope/schema. |

> **Unannotated fields:** gold metadata, methodology, headline results and future-scope statements are empty in `eval/gold_set.json` and `eval/annotation_template.csv`. Metrics that depend on them are marked `UNANNOTATED`; no values were invented. Fill the template, save it as `eval/annotations.csv`, and rerun with `--gold --annotations eval/annotations.csv`.

## Search detail

| Query | K | Hits | Hit@K | MRR | First rank | Status | Notes |
| --- | ---: | ---: | ---: | ---: | ---: | --- | --- |
| attention is all you need transformer | 5 | 0 | 0.000 | 0.000 | — | `partial` | SOURCE_UNAVAILABLE: semanticscholar did not return results: semanticscholar rate limit reached |
| BERT pre-training deep bidirectional transformers | 5 | 1 | 1.000 | 0.500 | 2 | `partial` | SOURCE_UNAVAILABLE: semanticscholar did not return results: semanticscholar rate limit reached |
| retrieval augmented generation knowledge intensive NLP | 5 | 0 | 0.000 | 0.000 | — | `partial` | SOURCE_UNAVAILABLE: semanticscholar did not return results: semanticscholar rate limit reached |

Search provenance: gemini / gemini-3.5-flash-lite · prompts: summary=summary.v3:skim, summary_understand=summary.v3:understand, methodology=methodology.v1, results=results.v1, ask=ask.v1, support=evidence_support.v2 · temperature: extraction=0.0, support=0.0

## Extraction detail

| Paper | Gold status | Overall | Metadata | Methodology | Results | Future scope |
| --- | --- | ---: | ---: | ---: | ---: | ---: |
| demo-transformer | **UNANNOTATED** | — | — | — | — | — |
| demo-bert | **UNANNOTATED** | — | — | — | — | — |
| demo-rag | **UNANNOTATED** | — | — | — | — | — |

Extraction provenance: gemini / gemini-3.5-flash-lite · prompts: summary=summary.v3:skim, summary_understand=summary.v3:understand, methodology=methodology.v1, results=results.v1, ask=ask.v1, support=evidence_support.v2 · temperature: extraction=0.0, support=0.0

## Future scope detail

| Paper | Extraction | Gold items | Extracted items | Matched | Recall | Human relevance |
| --- | --- | ---: | ---: | ---: | ---: | --- |
| demo-transformer | `computed` | 0 | 4 | 0 | — | **UNANNOTATED** |
| demo-bert | `computed` | 0 | 0 | 0 | — | **UNANNOTATED** |
| demo-rag | `computed` | 0 | 1 | 0 | — | **UNANNOTATED** |

| Paper | Type | Confidence | Statement | Gold match | Human relevance |
| --- | --- | --- | --- | --- | --- |
| demo-transformer | explicit_future_work | high | Plan to apply attention-based models to other tasks. | no | **UNANNOTATED** |
| demo-transformer | explicit_future_work | high | Plan to extend the Transformer to problems involving input and output modalities other than text. | no | **UNANNOTATED** |
| demo-transformer | explicit_future_work | high | Plan to investigate local, restricted attention mechanisms to efficiently handle large inputs and outputs such as images, audio and video. | no | **UNANNOTATED** |
| demo-transformer | explicit_future_work | high | Making generation less sequential is another research goal. | no | **UNANNOTATED** |
| demo-rag | explicit_future_work | high | Investigate if the two components can be jointly pre-trained from scratch, either with a denoising objective similar to BART or some another objective. | no | **UNANNOTATED** |

Warnings:

- **demo-bert:** `NO_FUTURE_SCOPE` No future work, limitations or open problems were found in the indexed text.

> **Relevance rating:** fill `future_scope_N_relevance` in the annotation template (for example 1-5). Until a human fills it, the column stays `UNANNOTATED`; no rating is inferred.

## Citation support detail

**Raw model claims:** claims=50; excerpts found=45/50; judged=37; supported=33; judge errors=8.

**After evidence filter:** claims=44; excerpts found=44/44; judged=44; supported=38; judge errors=0.

Filtered-claim failures:

| Claim | Field | Reason |
| --- | --- | --- |
| demo-bert:results:13:result | result | judge_rejected |
| demo-bert:results:14:result | result | judge_rejected |
| demo-rag:results:0:dataset | dataset | judge_rejected |
| demo-rag:results:1:dataset | dataset | judge_rejected |
| demo-rag:results:2:metric | metric | judge_rejected |
| demo-rag:results:3:metric | metric | judge_rejected |

Citation provenance: gemini / gemini-3.5-flash-lite · prompts: summary=summary.v3:skim, summary_understand=summary.v3:understand, methodology=methodology.v1, results=results.v1, ask=ask.v1, support=evidence_support.v2 · temperature: extraction=0.0, support=0.0

## MCP tool detail

Listed tools: analyse_project, ask_paper, compare_papers, extract_future_scope, extract_methodology, extract_results, get_paper, read_paper, search_papers, suggest_improvements, summarize_paper. Missing: none.

| Tool | Response | Schema | Passed | Seconds | Detail |
| --- | --- | --- | --- | ---: | --- |
| search_papers | `ok` | yes | yes | 13.969 |  |
| get_paper | `ok` | yes | yes | 0.041 |  |
| read_paper | `ok` | yes | yes | 0.05 |  |
| summarize_paper | `partial` | yes | yes | 0.04 |  |
| extract_methodology | `ok` | yes | yes | 0.046 |  |
| extract_results | `ok` | yes | yes | 0.034 |  |
| ask_paper | `ok` | yes | yes | 19.338 |  |
| compare_papers | `partial` | yes | yes | 0.065 |  |

MCP provenance: gemini / gemini-3.5-flash-lite · prompts: summary=summary.v3:skim, summary_understand=summary.v3:understand, methodology=methodology.v1, results=results.v1, ask=ask.v1, support=evidence_support.v2 · temperature: extraction=0.0, support=0.0
