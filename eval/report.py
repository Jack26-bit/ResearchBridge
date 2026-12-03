"""Render evaluation results as JSON and a Markdown table."""

from __future__ import annotations

from typing import Any


def _pct(value: Any) -> str:
    if value is None:
        return "—"
    return f"{float(value) * 100:.1f}%"


def _score(value: Any) -> str:
    if value is None:
        return "—"
    return f"{float(value):.3f}"


def _status(value: Any) -> str:
    if value == "unannotated":
        return "**UNANNOTATED**"
    if value == "not_run":
        return "**NOT RUN**"
    if value == "not_available":
        return "**NOT AVAILABLE**"
    if value == "no_claims":
        return "no claims"
    return f"`{value}`"


def _inline_provenance(provenance: dict[str, Any] | None) -> str:
    provenance = provenance or {}
    prompts = provenance.get("prompt_versions") or {}
    temperature = provenance.get("temperature") or {}
    prompt_text = ", ".join(f"{key}={value}" for key, value in prompts.items())
    return (
        f"{provenance.get('provider', '?')} / {provenance.get('model', '?')} · "
        f"prompts: {prompt_text} · "
        f"temperature: extraction={temperature.get('extraction')}, "
        f"support={temperature.get('support_judge')}"
    )


def _metric_rows(result: dict[str, Any]) -> list[tuple[str, str, str, str, str]]:
    metrics = result.get("metrics") or {}
    search = metrics.get("search") or {}
    aggregate = search.get("aggregate") or {}
    k = search.get("k_default", "K")
    agreement = metrics.get("extraction_agreement") or {}
    overall = agreement.get("overall") or {}
    citation = metrics.get("citation_support") or {}
    filtered_citation = citation.get("filtered") or citation
    raw_citation = citation.get("raw_model") or {}
    mcp = metrics.get("mcp_tool_pass_rate") or {}

    annotated = f"{agreement.get('papers_annotated', 0)}/{agreement.get('papers_total', 0)} papers"
    partial = aggregate.get("partial") or {}
    rows = [
        (
            f"Search Hit@{k}",
            _status(aggregate.get("status", search.get("status", "not_run"))),
            _score(aggregate.get("hit_at_5")),
            f"{aggregate.get('scored_queries', 0)}/{aggregate.get('query_count', 0)} queries",
            "At least one known relevant paper in the top 5.",
        ),
        (
            f"Search MRR@{k}",
            _status(aggregate.get("status", search.get("status", "not_run"))),
            _score(aggregate.get("mrr")),
            f"{aggregate.get('scored_queries', 0)}/{aggregate.get('query_count', 0)} queries",
            "Mean reciprocal rank of the first known relevant paper.",
        ),
        (
            f"Search Hit@{k} (partial queries)",
            _status("partial" if partial.get("scored_queries") else "not_run"),
            _score(partial.get("hit_at_5")),
            f"{partial.get('scored_queries', 0)} partial queries",
            "Queries where at least one source failed or a fallback was used.",
        ),
        (
            f"Search MRR@{k} (partial queries)",
            _status("partial" if partial.get("scored_queries") else "not_run"),
            _score(partial.get("mrr")),
            f"{partial.get('scored_queries', 0)} partial queries",
            "Partial queries are reported separately and never hidden in the overall mean.",
        ),
        (
            "Extraction agreement (metadata)",
            _status(
                (agreement.get("areas") or {})
                .get("metadata", {})
                .get("status", agreement.get("status"))
            ),
            _score((agreement.get("areas") or {}).get("metadata", {}).get("agreement")),
            annotated,
            "Gold metadata fields are blank; humans must fill them.",
        ),
        (
            "Extraction agreement (methodology)",
            _status(
                (agreement.get("areas") or {})
                .get("methodology", {})
                .get("status", agreement.get("status"))
            ),
            _score((agreement.get("areas") or {}).get("methodology", {}).get("agreement")),
            annotated,
            "Gold methodology fields are blank; humans must fill them.",
        ),
        (
            "Extraction agreement (results)",
            _status(
                (agreement.get("areas") or {})
                .get("results", {})
                .get("status", agreement.get("status"))
            ),
            _score((agreement.get("areas") or {}).get("results", {}).get("agreement")),
            annotated,
            "Gold headline results are blank; humans must fill them.",
        ),
        (
            "Extraction agreement (future scope)",
            _status(
                (agreement.get("areas") or {})
                .get("future_scope", {})
                .get("status", agreement.get("status"))
            ),
            _score((agreement.get("areas") or {}).get("future_scope", {}).get("agreement")),
            annotated,
            "Future-scope extraction is not implemented yet; relevance needs a human rating.",
        ),
        (
            "Extraction agreement (overall)",
            _status(agreement.get("status", "unannotated")),
            _score(overall.get("agreement")),
            annotated,
            "Aggregate over annotated fields only.",
        ),
        (
            "Citation support (raw model claims)",
            _status(raw_citation.get("status", "not_run")),
            _pct(raw_citation.get("citation_support_rate")),
            (
                f"{raw_citation.get('supported_claims', 0)}/"
                f"{raw_citation.get('judged_claims', 0)} claims"
            ),
            "Every model claim before the evidence-support filter.",
        ),
        (
            "Citation support (after filter)",
            _status(filtered_citation.get("status", "not_run")),
            _pct(filtered_citation.get("citation_support_rate")),
            (
                f"{filtered_citation.get('supported_claims', 0)}/"
                f"{filtered_citation.get('judged_claims', 0)} claims"
            ),
            "Claims that survived excerpt verification and the support judge.",
        ),
        (
            "MCP tool pass rate",
            _status(mcp.get("status", "not_run")),
            _pct(mcp.get("pass_rate")),
            f"{mcp.get('passed', 0)}/{mcp.get('total', 0)} tools",
            "Every tool called over stdio and validated against the envelope/schema.",
        ),
    ]
    return rows


def build_markdown(result: dict[str, Any]) -> str:
    """Build the human-readable evaluation report."""
    provenance = result.get("provenance") or {}
    metrics = result.get("metrics") or {}
    agreement = metrics.get("extraction_agreement") or {}
    search = metrics.get("search") or {}
    citation = metrics.get("citation_support") or {}
    filtered_citation = citation.get("filtered") or citation
    raw_citation = citation.get("raw_model") or {}
    mcp = metrics.get("mcp_tool_pass_rate") or {}
    paper_count = len(result.get("papers") or [])

    lines: list[str] = []
    lines.append(f"# ResearchBridge evaluation — {result.get('mode', 'sample')}")
    lines.append("")
    lines.append(f"- **Run:** `{result.get('run_id')}`")
    lines.append(f"- **Started:** {result.get('started_at')}")
    lines.append(f"- **Finished:** {result.get('finished_at')}")
    lines.append(f"- **Papers:** {paper_count}")
    lines.append(f"- **Provenance:** {_inline_provenance(provenance)}")
    annotated_count = agreement.get("papers_annotated", 0)
    paper_total = agreement.get("papers_total", 0)
    lines.append(f"- **Annotations:** **{annotated_count}/{paper_total} papers annotated**")
    stats = agreement.get("annotation_stats") or {}
    lines.append(
        "- **Gold values present:** "
        f"metadata={stats.get('metadata_values', 0)}, "
        f"methodology={stats.get('methodology_values', 0)}, "
        f"results={stats.get('result_cells', 0)}, "
        f"future_scope={stats.get('future_scope_statements', 0)}"
    )
    lines.append("")
    lines.append("## Metrics")
    lines.append("")
    lines.append("| Metric | Status | Value | Sample | Notes |")
    lines.append("| --- | --- | ---: | --- | --- |")
    for row in _metric_rows(result):
        lines.append("| " + " | ".join(row) + " |")
    lines.append("")
    if agreement.get("status") in {"unannotated", "partial"}:
        lines.append(
            "> **Unannotated fields:** gold metadata, methodology, headline results and "
            "future-scope statements are empty in `eval/gold_set.json` and "
            "`eval/annotation_template.csv`. Metrics that depend on them are marked "
            "`UNANNOTATED`; no values were invented. Fill the template, save it as "
            "`eval/annotations.csv`, and rerun with `--gold --annotations eval/annotations.csv`."
        )
        lines.append("")

    lines.append("## Search detail")
    lines.append("")
    if search.get("queries"):
        lines.append("| Query | K | Hits | Hit@K | MRR | First rank | Status | Notes |")
        lines.append("| --- | ---: | ---: | ---: | ---: | ---: | --- | --- |")
        for query in search["queries"]:
            notes = "; ".join(
                f"{warning.get('code')}: {warning.get('message', '')[:100]}"
                for warning in (query.get("warnings") or [])
            )
            lines.append(
                "| "
                + " | ".join(
                    [
                        str(query.get("query", "")),
                        str(query.get("k", "")),
                        str(query.get("hits", 0)),
                        _score(query.get("hit_at_k")),
                        _score(query.get("mrr")),
                        str(query.get("first_relevant_rank") or "—"),
                        _status(query.get("status")),
                        notes,
                    ]
                )
                + " |"
            )
    else:
        lines.append("No search queries ran.")
    lines.append("")
    lines.append(f"Search provenance: {_inline_provenance(search.get('provenance'))}")
    lines.append("")

    lines.append("## Extraction detail")
    lines.append("")
    if agreement.get("per_paper"):
        lines.append(
            "| Paper | Gold status | Overall | Metadata | Methodology | Results | Future scope |"
        )
        lines.append("| --- | --- | ---: | ---: | ---: | ---: | ---: |")
        for paper in agreement["per_paper"]:
            areas = paper.get("areas") or {}
            overall = paper.get("overall") or {}
            lines.append(
                "| "
                + " | ".join(
                    [
                        str(paper.get("paper_key")),
                        _status(paper.get("status")),
                        _score(overall.get("agreement")),
                        _score((areas.get("metadata") or {}).get("agreement")),
                        _score((areas.get("methodology") or {}).get("agreement")),
                        _score((areas.get("results") or {}).get("agreement")),
                        _score((areas.get("future_scope") or {}).get("agreement")),
                    ]
                )
                + " |"
            )
    else:
        lines.append("No extraction results.")
    lines.append("")
    lines.append(f"Extraction provenance: {_inline_provenance(agreement.get('provenance'))}")
    lines.append("")

    lines.append("## Citation support detail")
    lines.append("")
    for label, block in (
        ("Raw model claims", raw_citation),
        ("After evidence filter", filtered_citation),
    ):
        lines.append(
            f"**{label}:** claims={block.get('claims', 0)}; excerpts found="
            f"{block.get('excerpt_exists', 0)}/{block.get('claims', 0)}; "
            f"judged={block.get('judged_claims', 0)}; "
            f"supported={block.get('supported_claims', 0)}; "
            f"judge errors={block.get('judge_errors', 0)}."
        )
        lines.append("")
    failures = filtered_citation.get("failures") or []
    if failures:
        lines.append("Filtered-claim failures:")
        lines.append("")
        lines.append("| Claim | Field | Reason |")
        lines.append("| --- | --- | --- |")
        for failure in failures[:20]:
            lines.append(
                f"| {failure.get('claim_id')} | {failure.get('field')} | {failure.get('reason')} |"
            )
    else:
        lines.append("No citation failures after filtering.")
    lines.append("")
    lines.append(f"Citation provenance: {_inline_provenance(citation.get('provenance'))}")
    lines.append("")

    lines.append("## MCP tool detail")
    lines.append("")
    lines.append(
        f"Listed tools: {', '.join(mcp.get('listed_tools') or []) or 'none'}. "
        f"Missing: {', '.join(mcp.get('missing_tools') or []) or 'none'}."
    )
    lines.append("")
    if mcp.get("calls"):
        lines.append("| Tool | Response | Schema | Passed | Seconds | Detail |")
        lines.append("| --- | --- | --- | --- | ---: | --- |")
        for call in mcp["calls"]:
            lines.append(
                "| "
                + " | ".join(
                    [
                        str(call.get("tool")),
                        _status(call.get("status")),
                        "yes" if call.get("schema_valid") else "no",
                        "yes" if call.get("passed") else "no",
                        str(call.get("seconds", "")),
                        str(call.get("detail") or "")[:180],
                    ]
                )
                + " |"
            )
    else:
        lines.append("No MCP calls ran.")
    lines.append("")
    lines.append(f"MCP provenance: {_inline_provenance(mcp.get('provenance'))}")
    lines.append("")

    warnings = result.get("warnings") or []
    if warnings:
        lines.append("## Run warnings")
        lines.append("")
        for warning in warnings:
            lines.append(f"- **{warning.get('code')}**: {warning.get('message')}")
        lines.append("")

    return "\n".join(lines).rstrip() + "\n"
