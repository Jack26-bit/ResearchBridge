"""Run the ResearchBridge evaluation harness end to end.

Usage:
    python -m eval.harness --sample
    python -m eval.harness --gold --annotations eval/annotations.csv

The sample mode uses the three demo papers and intentionally leaves all gold
annotations empty, so gold-dependent metrics are reported as UNANNOTATED.
"""

from __future__ import annotations

import argparse
import asyncio
import json
import sys
import uuid
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
for _path in (ROOT, ROOT / "backend"):
    if str(_path) not in sys.path:
        sys.path.insert(0, str(_path))

from sqlalchemy import delete, select  # noqa: E402

from app.acquisition.base import normalize_arxiv_id  # noqa: E402
from app.config import get_settings  # noqa: E402
from app.db import session_scope  # noqa: E402
from app.intelligence.evidence import SUPPORT_TEMPERATURE  # noqa: E402
from app.intelligence.extraction import (  # noqa: E402
    EXTRACTION_TEMPERATURE,
    extract_methodology,
    extract_results,
    summarize_paper,
)
from app.intelligence.future_scope import extract_future_scope  # noqa: E402
from app.llm.prompts import (  # noqa: E402
    SUPPORT_PROMPT_VERSION,
    prompt_version,
)
from app.models.db import Extraction  # noqa: E402
from app.services.auth import get_user_by_token  # noqa: E402
from app.services.context import build_context  # noqa: E402
from app.services.papers import get_paper_any_identifier  # noqa: E402
from app.services.papers import search_papers as search_papers_service  # noqa: E402
from eval.annotations import apply_annotations, load_annotation_csv  # noqa: E402
from eval.citation import audit_citations, build_claims  # noqa: E402
from eval.mcp_suite import run_mcp_tool_suite  # noqa: E402
from eval.metrics import (  # noqa: E402
    aggregate_extraction_agreements,
    aggregate_search,
    blank_annotations,
    extraction_agreement,
    normalise_text,
    search_query_scores,
)
from eval.report import build_markdown  # noqa: E402


def configure_console() -> None:
    for stream in (sys.stdout, sys.stderr):
        reconfigure = getattr(stream, "reconfigure", None)
        if reconfigure is not None:
            reconfigure(encoding="utf-8", errors="replace")


def utc_now() -> str:
    return datetime.now(UTC).isoformat()


def log(message: str) -> None:
    print(message, file=sys.stderr)


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Run the ResearchBridge evaluation harness.")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--sample", action="store_true", help="Use the three-paper demo sample.")
    mode.add_argument("--gold", action="store_true", help="Use the 30-paper gold set.")
    parser.add_argument(
        "--annotations",
        type=Path,
        help="CSV annotation file to overlay on the gold set (e.g. eval/annotations.csv).",
    )
    parser.add_argument("--name", default="sample", help="Output file stem.")
    parser.add_argument(
        "--output-dir",
        type=Path,
        default=ROOT / "eval" / "results",
        help="Directory for JSON and Markdown results.",
    )
    parser.add_argument("--k", type=int, default=None, help="Override K for every search query.")
    parser.add_argument(
        "--refresh",
        action="store_true",
        help="Delete cached extractions for the selected papers before running.",
    )
    parser.add_argument("--skip-search", action="store_true")
    parser.add_argument("--skip-extraction", action="store_true")
    parser.add_argument("--skip-citation", action="store_true")
    parser.add_argument("--skip-mcp", action="store_true")
    parser.add_argument(
        "--no-support-judge",
        action="store_true",
        help="Only check excerpt existence; do not call the support judge.",
    )
    parser.add_argument(
        "--fail-on-error",
        action="store_true",
        help="Return exit code 1 when a requested metric could not run.",
    )
    parser.add_argument("--mcp-timeout", type=float, default=180.0)
    return parser


def load_manifest(args: argparse.Namespace) -> dict[str, Any]:
    path = ROOT / "eval" / ("gold_set.json" if args.gold else "sample.json")
    manifest = json.loads(path.read_text(encoding="utf-8"))
    manifest["_manifest_path"] = str(path.relative_to(ROOT))
    if args.annotations is not None:
        if not args.annotations.exists():
            raise SystemExit(f"annotation CSV not found: {args.annotations}")
        overrides = load_annotation_csv(args.annotations)
        changed = apply_annotations(manifest.get("papers") or [], overrides)
        manifest["_annotation_source"] = str(args.annotations)
        manifest["_annotated_papers"] = changed
    return manifest


def normalise_manifest(
    manifest: dict[str, Any],
    *,
    default_k: int | None,
) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    papers: list[dict[str, Any]] = []
    key_to_arxiv: dict[str, str] = {}
    for item in manifest.get("papers") or []:
        paper_key = str(item["paper_key"])
        arxiv_id = normalize_arxiv_id(item.get("arxiv_id"))
        if not arxiv_id:
            raise SystemExit(f"paper {paper_key} has no valid arXiv id")
        key_to_arxiv[paper_key] = arxiv_id
        papers.append(
            {
                "paper_key": paper_key,
                "category": item.get("category"),
                "arxiv_id": arxiv_id,
                "seed_title": (item.get("seed") or {}).get("title") or item.get("title") or "",
                "annotations": item.get("annotations") or blank_annotations(),
                "notes": item.get("notes"),
            }
        )

    queries: list[dict[str, Any]] = []
    for item in manifest.get("search_queries") or []:
        relevant = item.get("relevant_arxiv_ids")
        if relevant is None:
            relevant = [key_to_arxiv.get(key) for key in (item.get("relevant") or [])]
        relevant = [value for value in relevant if value]
        k = default_k or int(item.get("k") or 5)
        queries.append(
            {
                "query_id": item.get("query_id") or item.get("query"),
                "category": item.get("category"),
                "query": item.get("query"),
                "relevant_arxiv_ids": relevant,
                "k": k,
            }
        )
    return papers, queries


def snapshot_provenance(context: Any) -> dict[str, Any]:
    settings = context.settings
    return {
        "provider": settings.llm_provider,
        "model": context.llm.model_name,
        "prompt_versions": {
            "summary": prompt_version("summary", "skim"),
            "summary_understand": prompt_version("summary", "understand"),
            "methodology": prompt_version("methodology"),
            "results": prompt_version("results"),
            "ask": prompt_version("ask"),
            "support": SUPPORT_PROMPT_VERSION,
        },
        "temperature": {
            "extraction": EXTRACTION_TEMPERATURE,
            "support_judge": SUPPORT_TEMPERATURE,
        },
        "embedding_model": settings.embedding_model,
        "chunking": {
            "chunk_size": settings.chunk_size,
            "chunk_overlap": settings.chunk_overlap,
        },
    }


async def resolve_papers(
    context: Any,
    records: list[dict[str, Any]],
) -> tuple[list[dict[str, Any]], list[dict[str, str]]]:
    resolved: list[dict[str, Any]] = []
    warnings: list[dict[str, str]] = []
    for record in records:
        try:
            paper = await get_paper_any_identifier(
                context,
                record["arxiv_id"],
                user=context.user,
            )
        except Exception as exc:
            warnings.append(
                {
                    "code": "PAPER_RESOLVE_FAILED",
                    "message": f"{record['paper_key']} ({record['arxiv_id']}): {exc}",
                }
            )
            continue
        resolved.append(
            {
                **record,
                "paper_id": str(paper.id),
                "title": paper.title,
                "metadata": {
                    "title": paper.title,
                    "authors": [author.get("name", "") for author in paper.authors or []],
                    "year": paper.year,
                    "venue": paper.venue,
                },
            }
        )
    return resolved, warnings


async def refresh_extractions(session: Any, paper_ids: list[str]) -> int:
    if not paper_ids:
        return 0
    result = await session.execute(
        delete(Extraction).where(Extraction.paper_id.in_([uuid.UUID(item) for item in paper_ids]))
    )
    await session.commit()
    return int(result.rowcount or 0)


async def extraction_provenance(
    session: Any,
    *,
    paper_id: str,
    kind: str,
    version: str,
    model: str,
) -> dict[str, Any]:
    row = await session.scalar(
        select(Extraction)
        .where(
            Extraction.paper_id == uuid.UUID(paper_id),
            Extraction.kind == kind,
            Extraction.prompt_version == version,
            Extraction.support_prompt_version == SUPPORT_PROMPT_VERSION,
            Extraction.model == model,
        )
        .order_by(Extraction.created_at.desc())
        .limit(1)
    )
    if row is None:
        return {
            "model": model,
            "prompt_version": version,
            "support_prompt_version": SUPPORT_PROMPT_VERSION,
            "temperature": EXTRACTION_TEMPERATURE,
            "created_at": None,
        }
    return {
        "model": row.model,
        "prompt_version": row.prompt_version,
        "support_prompt_version": row.support_prompt_version,
        "temperature": row.temperature,
        "created_at": row.created_at.isoformat(),
    }


async def run_extractions(
    context: Any,
    resolved: list[dict[str, Any]],
) -> tuple[dict[str, dict[str, Any]], list[dict[str, str]]]:
    results: dict[str, dict[str, Any]] = {}
    warnings: list[dict[str, str]] = []
    version_by_kind = {
        "summary": prompt_version("summary", "skim"),
        "methodology": prompt_version("methodology"),
        "results": prompt_version("results"),
        "future_scope": prompt_version("future_scope", "include_limitations"),
    }
    for paper in resolved:
        per_paper: dict[str, Any] = {}
        calls = (
            ("summary", summarize_paper, "skim"),
            ("methodology", extract_methodology, None),
            ("results", extract_results, None),
            ("future_scope", extract_future_scope, None),
        )
        for kind, extractor, mode in calls:
            try:
                if mode is None:
                    outcome = await extractor(context, paper["paper_id"])
                else:
                    outcome = await extractor(context, paper["paper_id"], mode=mode)
                data = outcome.data.model_dump(mode="json")
                provenance = await extraction_provenance(
                    context.session,
                    paper_id=paper["paper_id"],
                    kind=kind,
                    version=version_by_kind[kind],
                    model=context.llm.model_name,
                )
                entry: dict[str, Any] = {
                    "status": "computed",
                    "raw_fields": outcome.raw_fields,
                    "dropped": outcome.dropped,
                    "warnings": [warning.model_dump(mode="json") for warning in outcome.warnings],
                    "provenance": provenance,
                }
                if kind == "future_scope":
                    entry["items"] = data.get("items") or []
                else:
                    entry["mode"] = data.get("mode")
                    entry["fields"] = data.get("fields") or []
                per_paper[kind] = entry
                log(f"extracted {paper['arxiv_id']} {kind}")
            except Exception as exc:
                per_paper[kind] = {
                    "status": "error",
                    "error": str(exc),
                    "fields": [],
                    "warnings": [],
                    "provenance": None,
                }
                warnings.append(
                    {
                        "code": "EXTRACTION_FAILED",
                        "message": f"{paper['paper_key']} {kind}: {exc}",
                    }
                )
                log(f"extraction failed {paper['arxiv_id']} {kind}: {exc}")
        results[paper["paper_key"]] = per_paper
    return results, warnings


async def run_search(
    context: Any,
    queries: list[dict[str, Any]],
    resolved: list[dict[str, Any]],
    *,
    default_k: int | None,
) -> dict[str, Any]:
    rows: list[dict[str, Any]] = []
    for query in queries:
        relevant = set(query["relevant_arxiv_ids"])
        k = query["k"]
        if not relevant:
            rows.append(
                {
                    "query_id": query["query_id"],
                    "query": query["query"],
                    "k": k,
                    "status": "unannotated",
                    "hit_at_k": None,
                    "mrr": None,
                    "first_relevant_rank": None,
                    "hits": 0,
                    "relevant_total": 0,
                    "retrieved": [],
                    "warnings": [],
                }
            )
            continue

        seed_by_title = {
            normalise_text(item["seed_title"]): item["arxiv_id"]
            for item in resolved
            if item["arxiv_id"] in relevant and item["seed_title"]
        }
        warnings: list[dict[str, str]] = []
        try:
            results, service_warnings, _papers = await search_papers_service(
                context,
                query=query["query"],
                limit=k,
            )
            warnings = [
                {"code": warning.code, "message": warning.message} for warning in service_warnings
            ]
            retrieved: list[dict[str, Any]] = []
            ranked_ids: list[str] = []
            for rank, result in enumerate(results, start=1):
                arxiv_id = normalize_arxiv_id(result.arxiv_id)
                matched_id = arxiv_id if arxiv_id in relevant else None
                if matched_id is None:
                    matched_id = seed_by_title.get(normalise_text(result.title))
                retrieved.append(
                    {
                        "rank": rank,
                        "paper_id": result.paper_id,
                        "arxiv_id": arxiv_id,
                        "title": result.title,
                        "relevant": matched_id is not None,
                    }
                )
                ranked_ids.append(matched_id or result.paper_id)
            scores = search_query_scores(
                relevant_ids=sorted(relevant),
                ranked_ids=ranked_ids,
                k=k,
            )
            if results:
                status = "partial" if warnings else "computed"
            elif any(item["code"] == "SOURCE_UNAVAILABLE" for item in warnings):
                status = "source_error"
            else:
                status = "computed"
            rows.append(
                {
                    "query_id": query["query_id"],
                    "query": query["query"],
                    "k": k,
                    "status": status,
                    "hit_at_k": scores["hit_at_k"],
                    "mrr": scores["mrr"],
                    "first_relevant_rank": scores["first_relevant_rank"],
                    "hits": scores["hits"],
                    "relevant_total": scores["relevant_total"],
                    "retrieved": retrieved,
                    "warnings": warnings,
                }
            )
        except Exception as exc:
            rows.append(
                {
                    "query_id": query["query_id"],
                    "query": query["query"],
                    "k": k,
                    "status": "error",
                    "hit_at_k": None,
                    "mrr": None,
                    "first_relevant_rank": None,
                    "hits": 0,
                    "relevant_total": len(relevant),
                    "retrieved": [],
                    "warnings": [{"code": "SEARCH_FAILED", "message": str(exc)}],
                }
            )
            log(f"search failed {query['query_id']}: {exc}")

    aggregate = aggregate_search(rows)
    return {
        "status": aggregate["status"],
        "k_default": default_k or (queries[0]["k"] if queries else None),
        "queries": rows,
        "aggregate": aggregate,
    }


def aggregate_annotation_stats(per_paper: list[dict[str, Any]]) -> dict[str, Any]:
    keys = (
        "metadata_values",
        "methodology_values",
        "result_cells",
        "future_scope_statements",
        "total_values",
    )
    totals: dict[str, int] = {key: 0 for key in keys}
    for item in per_paper:
        stats = item.get("annotation_stats") or {}
        for key in keys:
            totals[key] += int(stats.get(key) or 0)
    totals["papers_annotated"] = sum(1 for item in per_paper if item.get("status") != "unannotated")
    totals["papers_with_values"] = sum(
        1
        for item in per_paper
        if int((item.get("annotation_stats") or {}).get("total_values") or 0) > 0
    )
    totals["papers_total"] = len(per_paper)
    return totals


def not_run_metric(reason: str) -> dict[str, Any]:
    return {
        "status": "not_run",
        "reason": reason,
        "pass_rate": None,
        "passed": 0,
        "total": 0,
        "calls": [],
        "queries": [],
        "aggregate": {
            "status": "not_run",
            "hit_at_5": None,
            "mrr": None,
            "scored_queries": 0,
            "query_count": 0,
            "clean": {"hit_at_5": None, "mrr": None, "scored_queries": 0},
            "partial": {"hit_at_5": None, "mrr": None, "scored_queries": 0},
            "partial_query_ids": [],
        },
        "claims": 0,
        "supported_claims": 0,
        "judged_claims": 0,
        "citation_support_rate": None,
        "failures": [],
        "details": [],
        "papers_annotated": 0,
        "papers_total": 0,
        "per_paper": [],
    }


async def run_harness(args: argparse.Namespace) -> int:
    started_at = utc_now()
    settings = get_settings()
    manifest = load_manifest(args)
    records, queries = normalise_manifest(manifest, default_k=args.k)
    warnings: list[dict[str, str]] = []
    metrics: dict[str, Any] = {}
    resolved: list[dict[str, Any]] = []
    extraction_by_key: dict[str, dict[str, Any]] = {}
    agreement_by_key: dict[str, dict[str, Any]] = {}
    per_paper_agreement: list[dict[str, Any]] = []
    provenance: dict[str, Any] = {}

    async with session_scope() as session:
        user = None
        if settings.researchbridge_api_token:
            try:
                user = await get_user_by_token(session, settings.researchbridge_api_token)
            except Exception as exc:
                warnings.append(
                    {
                        "code": "AUTH_FAILED",
                        "message": f"Could not resolve RESEARCHBRIDGE_API_TOKEN: {exc}",
                    }
                )
        context = build_context(session, user=user)
        provenance = snapshot_provenance(context)

        resolved, resolve_warnings = await resolve_papers(context, records)
        warnings.extend(resolve_warnings)

        if args.refresh and resolved:
            deleted = await refresh_extractions(
                session,
                [paper["paper_id"] for paper in resolved],
            )
            log(f"deleted {deleted} cached extraction(s)")

        if not args.skip_extraction:
            extraction_by_key, extraction_warnings = await run_extractions(context, resolved)
            warnings.extend(extraction_warnings)
        else:
            extraction_by_key = {paper["paper_key"]: {} for paper in resolved}
            warnings.append({"code": "SKIPPED", "message": "Extraction skipped by flag."})

        if not args.skip_search:
            metrics["search"] = await run_search(
                context,
                queries,
                resolved,
                default_k=args.k,
            )
        else:
            metrics["search"] = not_run_metric("Skipped by --skip-search.")
            warnings.append({"code": "SKIPPED", "message": "Search skipped by flag."})

        for paper in resolved:
            extraction = extraction_by_key.get(paper["paper_key"], {})
            scope_entry = extraction.get("future_scope") or {}
            actual = {
                "metadata": paper.get("metadata"),
                "methodology": (extraction.get("methodology") or {}).get("fields") or [],
                "results": (extraction.get("results") or {}).get("fields") or [],
                "future_scope": (
                    scope_entry.get("items") or []
                    if scope_entry.get("status") == "computed"
                    else None
                ),
            }
            agreement = extraction_agreement(paper["annotations"], actual)
            agreement["paper_key"] = paper["paper_key"]
            agreement_by_key[paper["paper_key"]] = agreement
            per_paper_agreement.append(agreement)

        if per_paper_agreement:
            agreement_metric = aggregate_extraction_agreements(per_paper_agreement)
            agreement_metric["annotation_stats"] = aggregate_annotation_stats(per_paper_agreement)
            agreement_metric["papers"] = [
                {
                    "paper_key": paper["paper_key"],
                    "category": paper.get("category"),
                    "arxiv_id": paper["arxiv_id"],
                    "paper_id": paper["paper_id"],
                    "title": paper["title"],
                    "gold_status": agreement_by_key[paper["paper_key"]]["status"],
                    "extraction_status": {
                        kind: (extraction_by_key.get(paper["paper_key"], {}).get(kind) or {}).get(
                            "status", "not_run"
                        )
                        for kind in ("summary", "methodology", "results", "future_scope")
                    },
                    "extraction_provenance": {
                        kind: (extraction_by_key.get(paper["paper_key"], {}).get(kind) or {}).get(
                            "provenance"
                        )
                        for kind in ("summary", "methodology", "results", "future_scope")
                    },
                }
                for paper in resolved
            ]
            metrics["extraction_agreement"] = agreement_metric
        else:
            metrics["extraction_agreement"] = {
                **not_run_metric("No papers resolved."),
                "overall": None,
                "annotation_stats": aggregate_annotation_stats([]),
            }

        future_papers: list[dict[str, Any]] = []
        for paper in resolved:
            scope_entry = (extraction_by_key.get(paper["paper_key"], {}) or {}).get(
                "future_scope"
            ) or {}
            area = ((agreement_by_key.get(paper["paper_key"], {}) or {}).get("areas") or {}).get(
                "future_scope"
            ) or {}
            future_papers.append(
                {
                    "paper_key": paper["paper_key"],
                    "title": paper["title"],
                    "extraction_status": scope_entry.get("status", "not_run"),
                    "gold_items": int(area.get("gold_items") or 0),
                    "extracted_items": int(area.get("extracted_items") or 0),
                    "matched": int(area.get("matched") or 0),
                    "recall": area.get("recall"),
                    "precision": area.get("precision"),
                    "agreement": area.get("agreement"),
                    "human_relevance": area.get("human_relevance") or [],
                    "rating_status": area.get("rating_status", "unannotated"),
                    "items": scope_entry.get("items") or [],
                    "matches": area.get("items") or [],
                    "warnings": scope_entry.get("warnings") or [],
                }
            )
        future_area = ((metrics.get("extraction_agreement") or {}).get("areas") or {}).get(
            "future_scope"
        ) or {}
        if future_papers:
            metrics["future_scope"] = {
                **future_area,
                "gold_items": sum(int(paper.get("gold_items") or 0) for paper in future_papers),
                "extracted_items": sum(
                    int(paper.get("extracted_items") or 0) for paper in future_papers
                ),
                "papers": future_papers,
            }
        else:
            metrics["future_scope"] = {
                "status": "not_run",
                "reason": "No papers resolved.",
                "matched": 0,
                "gold_items": 0,
                "extracted_items": 0,
                "precision": None,
                "recall": None,
                "agreement": None,
                "papers": [],
            }

        if not args.skip_citation:
            filtered_claims: list[dict[str, Any]] = []
            raw_claims: list[dict[str, Any]] = []
            raw_available = False
            for paper in resolved:
                extraction = extraction_by_key.get(paper["paper_key"], {})
                filtered_claims.extend(
                    build_claims(paper["paper_key"], paper["paper_id"], extraction)
                )
                if any(
                    (extraction.get(kind) or {}).get("raw_fields") is not None
                    for kind in ("summary", "methodology", "results")
                ):
                    raw_available = True
                raw_claims.extend(
                    build_claims(
                        paper["paper_key"],
                        paper["paper_id"],
                        extraction,
                        raw=True,
                    )
                )
            filtered = await audit_citations(
                session,
                context.llm,
                filtered_claims,
                judge_support=not args.no_support_judge,
            )
            raw_model = await audit_citations(
                session,
                context.llm,
                raw_claims,
                judge_support=not args.no_support_judge,
            )
            if not raw_available:
                raw_model["status"] = "not_available"
                raw_model["reason"] = (
                    "Raw model fields were not stored for these cached extractions; "
                    "rerun with --refresh."
                )
            metrics["citation_support"] = {
                **filtered,
                "filtered": filtered,
                "raw_model": raw_model,
            }
        else:
            metrics["citation_support"] = not_run_metric("Skipped by --skip-citation.")
            warnings.append({"code": "SKIPPED", "message": "Citation checks skipped by flag."})

    if not args.skip_mcp:
        if not resolved:
            metrics["mcp_tool_pass_rate"] = not_run_metric("No papers resolved.")
        elif not settings.researchbridge_api_token:
            metrics["mcp_tool_pass_rate"] = not_run_metric(
                "RESEARCHBRIDGE_API_TOKEN is not set; the MCP server needs a token."
            )
            warnings.append(
                {
                    "code": "MCP_SKIPPED",
                    "message": "MCP tools skipped because RESEARCHBRIDGE_API_TOKEN is not set.",
                }
            )
        else:
            metrics["mcp_tool_pass_rate"] = await run_mcp_tool_suite(
                paper_ids=[paper["paper_id"] for paper in resolved],
                arxiv_ids=[paper["arxiv_id"] for paper in resolved],
                search_query=(queries[0]["query"] if queries else "research paper"),
                timeout=args.mcp_timeout,
            )
    else:
        metrics["mcp_tool_pass_rate"] = not_run_metric("Skipped by --skip-mcp.")
        warnings.append({"code": "SKIPPED", "message": "MCP checks skipped by flag."})

    for metric in metrics.values():
        metric["provenance"] = provenance

    result = {
        "schema_version": "1.0",
        "run_id": uuid.uuid4().hex,
        "mode": "gold" if args.gold else "sample",
        "started_at": started_at,
        "finished_at": utc_now(),
        "manifest": {
            "path": manifest.get("_manifest_path"),
            "annotation_source": manifest.get("_annotation_source"),
            "papers": len(records),
            "queries": len(queries),
            "annotated_papers_from_csv": manifest.get("_annotated_papers", 0),
        },
        "provenance": provenance,
        "papers": [
            {
                "paper_key": paper["paper_key"],
                "category": paper.get("category"),
                "arxiv_id": paper["arxiv_id"],
                "paper_id": paper["paper_id"],
                "title": paper["title"],
                "gold_status": agreement_by_key.get(paper["paper_key"], {}).get("status"),
                "extraction_provenance": {
                    kind: (extraction_by_key.get(paper["paper_key"], {}).get(kind) or {}).get(
                        "provenance"
                    )
                    for kind in ("summary", "methodology", "results")
                },
            }
            for paper in resolved
        ],
        "metrics": metrics,
        "warnings": _dedupe_warnings(warnings),
    }

    output_dir = args.output_dir
    output_dir.mkdir(parents=True, exist_ok=True)
    json_path = output_dir / f"{args.name}.json"
    md_path = output_dir / f"{args.name}.md"
    markdown = build_markdown(result)
    json_path.write_text(json.dumps(result, indent=2, default=str) + "\n", encoding="utf-8")
    md_path.write_text(markdown, encoding="utf-8")

    print(markdown)
    log(f"wrote {json_path}")
    log(f"wrote {md_path}")

    if args.fail_on_error:
        fatal = []
        search_status = (metrics.get("search") or {}).get("aggregate", {}).get("status")
        if not args.skip_search and search_status in {"not_run", "error"}:
            fatal.append(f"search={search_status}")
        if not args.skip_extraction and any(
            (extraction_by_key.get(paper["paper_key"], {}).get(kind) or {}).get("status") == "error"
            for paper in resolved
            for kind in ("summary", "methodology", "results")
        ):
            fatal.append("extraction failed")
        if not args.skip_citation and (metrics.get("citation_support") or {}).get("status") in {
            "not_run",
            "error",
        }:
            fatal.append("citation not run")
        if not args.skip_mcp and (metrics.get("mcp_tool_pass_rate") or {}).get("status") in {
            "not_run",
            "error",
        }:
            fatal.append("MCP not run")
        if fatal:
            log("fatal: " + "; ".join(fatal))
            return 1
    return 0


def _dedupe_warnings(warnings: list[dict[str, str]]) -> list[dict[str, str]]:
    seen: set[tuple[str, str]] = set()
    result: list[dict[str, str]] = []
    for warning in warnings:
        key = (warning.get("code", ""), warning.get("message", ""))
        if key not in seen:
            seen.add(key)
            result.append(warning)
    return result


def main(argv: list[str] | None = None) -> int:
    configure_console()
    parser = build_parser()
    args = parser.parse_args(argv)
    try:
        return asyncio.run(run_harness(args))
    except KeyboardInterrupt:
        return 130


if __name__ == "__main__":
    raise SystemExit(main())
