# ResearchBridge evaluation — sample

- **Run:** `d83a8d484d084584a6aeb0f509fb51b6`
- **Started:** 2026-12-08T22:53:43.918938+00:00
- **Finished:** 2026-12-08T22:54:26.308348+00:00
- **Papers:** 3
- **Provenance:** extractive / extractive-v1 · prompts: summary=summary.v3:skim, summary_understand=summary.v3:understand, methodology=methodology.v1, results=results.v1, ask=ask.v1, support=evidence_support.v2 · temperature: extraction=0.0, support=0.0
- **Annotations:** **0/3 papers annotated**
- **Gold values present:** metadata=0, methodology=0, results=0, future_scope=0

## Metrics

| Metric | Status | Value | Sample | Notes |
| --- | --- | ---: | --- | --- |
| Search Hit@5 | `partial` | 0.333 | 3/3 queries | At least one known relevant paper in the top 5. |
| Search MRR@5 | `partial` | 0.167 | 3/3 queries | Mean reciprocal rank of the first known relevant paper. |
| Search Hit@5 (partial queries) | `partial` | 0.500 | 2 partial queries | Queries where at least one source failed or a fallback was used. |
| Search MRR@5 (partial queries) | `partial` | 0.250 | 2 partial queries | Partial queries are reported separately and never hidden in the overall mean. |
| Extraction agreement (metadata) | **UNANNOTATED** | — | 0/3 papers | Gold metadata fields are blank; humans must fill them. |
| Extraction agreement (methodology) | **UNANNOTATED** | — | 0/3 papers | Gold methodology fields are blank; humans must fill them. |
| Extraction agreement (results) | **UNANNOTATED** | — | 0/3 papers | Gold headline results are blank; humans must fill them. |
| Future-scope recall | **UNANNOTATED** | — | 0/0 gold statements | Recall against gold statements; the human relevance rating has its own column. |
| Extraction agreement (overall) | **UNANNOTATED** | — | 0/3 papers | Aggregate over annotated fields only. |
| Citation support (raw model claims) | `computed` | 100.0% | 38/38 claims | Every model claim before the evidence-support filter. |
| Citation support (after filter) | `computed` | 100.0% | 38/38 claims | Claims that survived excerpt verification and the support judge. |
| MCP tool pass rate | `computed` | 100.0% | 8/8 tools | Every tool called over stdio and validated against the envelope/schema. |

> **Unannotated fields:** gold metadata, methodology, headline results and future-scope statements are empty in `eval/gold_set.json` and `eval/annotation_template.csv`. Metrics that depend on them are marked `UNANNOTATED`; no values were invented. Fill the template, save it as `eval/annotations.csv`, and rerun with `--gold --annotations eval/annotations.csv`.

## Search detail

| Query | K | Hits | Hit@K | MRR | First rank | Status | Notes |
| --- | ---: | ---: | ---: | ---: | ---: | --- | --- |
| attention is all you need transformer | 5 | 0 | 0.000 | 0.000 | — | `partial` | SOURCE_UNAVAILABLE: semanticscholar did not return results: semanticscholar rate limit reached |
| BERT pre-training deep bidirectional transformers | 5 | 1 | 1.000 | 0.500 | 2 | `partial` | SOURCE_UNAVAILABLE: semanticscholar did not return results: semanticscholar rate limit reached |
| retrieval augmented generation knowledge intensive NLP | 5 | 0 | 0.000 | 0.000 | — | `computed` |  |

Search provenance: extractive / extractive-v1 · prompts: summary=summary.v3:skim, summary_understand=summary.v3:understand, methodology=methodology.v1, results=results.v1, ask=ask.v1, support=evidence_support.v2 · temperature: extraction=0.0, support=0.0

## Extraction detail

| Paper | Gold status | Overall | Metadata | Methodology | Results | Future scope |
| --- | --- | ---: | ---: | ---: | ---: | ---: |
| demo-transformer | **UNANNOTATED** | — | — | — | — | — |
| demo-bert | **UNANNOTATED** | — | — | — | — | — |
| demo-rag | **UNANNOTATED** | — | — | — | — | — |

Extraction provenance: extractive / extractive-v1 · prompts: summary=summary.v3:skim, summary_understand=summary.v3:understand, methodology=methodology.v1, results=results.v1, ask=ask.v1, support=evidence_support.v2 · temperature: extraction=0.0, support=0.0

## Future scope detail

| Paper | Extraction | Gold items | Extracted items | Matched | Recall | Human relevance |
| --- | --- | ---: | ---: | ---: | ---: | --- |
| demo-transformer | `computed` | 0 | 1 | 0 | — | **UNANNOTATED** |
| demo-bert | `computed` | 0 | 0 | 0 | — | **UNANNOTATED** |
| demo-rag | `computed` | 0 | 1 | 0 | — | **UNANNOTATED** |

| Paper | Type | Confidence | Statement | Gold match | Human relevance |
| --- | --- | --- | --- | --- | --- |
| demo-transformer | explicit_future_work | high | We plan to extend the Transformer to problems involving input and output modalities other than text and to investigate local, restricted attention mechanisms to efficiently hand... | no | **UNANNOTATED** |
| demo-rag | explicit_future_work | high | In future work, it may be fruitful to investigate if the two components can be jointly pre-trained from scratch, either with a denoising objective similar to BART or some anothe... | no | **UNANNOTATED** |

Warnings:

- **demo-bert:** `NO_FUTURE_SCOPE` No future work, limitations or open problems were found in the indexed text.

> **Relevance rating:** fill `future_scope_N_relevance` in the annotation template (for example 1-5). Until a human fills it, the column stays `UNANNOTATED`; no rating is inferred.

## Citation support detail

**Raw model claims:** claims=38; excerpts found=38/38; judged=38; supported=38; judge errors=0.

**After evidence filter:** claims=38; excerpts found=38/38; judged=38; supported=38; judge errors=0.

No citation failures after filtering.

Citation provenance: extractive / extractive-v1 · prompts: summary=summary.v3:skim, summary_understand=summary.v3:understand, methodology=methodology.v1, results=results.v1, ask=ask.v1, support=evidence_support.v2 · temperature: extraction=0.0, support=0.0

## MCP tool detail

Listed tools: analyse_project, ask_paper, compare_papers, explain_equation, extract_future_scope, extract_methodology, extract_results, find_citations, find_implementation, find_research_gaps, get_paper, read_paper, search_papers, suggest_improvements, summarize_paper. Missing: none.

| Tool | Response | Schema | Passed | Seconds | Detail |
| --- | --- | --- | --- | ---: | --- |
| search_papers | `ok` | yes | yes | 3.265 |  |
| get_paper | `ok` | yes | yes | 0.015 |  |
| read_paper | `ok` | yes | yes | 0.016 |  |
| summarize_paper | `ok` | yes | yes | 0.014 |  |
| extract_methodology | `ok` | yes | yes | 0.016 |  |
| extract_results | `ok` | yes | yes | 0.014 |  |
| ask_paper | `ok` | yes | yes | 0.027 |  |
| compare_papers | `ok` | yes | yes | 0.029 |  |

MCP provenance: extractive / extractive-v1 · prompts: summary=summary.v3:skim, summary_understand=summary.v3:understand, methodology=methodology.v1, results=results.v1, ask=ask.v1, support=evidence_support.v2 · temperature: extraction=0.0, support=0.0
