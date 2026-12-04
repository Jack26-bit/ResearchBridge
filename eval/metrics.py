"""Deterministic metric functions for the ResearchBridge evaluation harness.

These helpers deliberately avoid network, database and LLM calls so they can be
unit-tested and reused by CI. The harness feeds them live search and extraction
results.
"""

from __future__ import annotations

import re
from collections.abc import Sequence
from difflib import SequenceMatcher
from typing import Any

DEFAULT_MATCH_THRESHOLD = 0.72
METADATA_FIELDS = ("title", "authors", "year", "venue")
METHODOLOGY_FIELDS = ("algorithm", "architecture", "hyperparameter", "training_setup")
RESULT_FIELDS = ("dataset", "metric", "value", "baseline")
RESULT_FIELD_NAMES = {
    "dataset": "dataset",
    "metric": "metric",
    "value": "result",
    "baseline": "baseline",
}
FUTURE_SCOPE_KEYS = ("text", "statement", "value")

_SPACE_RE = re.compile(r"\s+")
_NON_WORD_RE = re.compile(r"[^a-z0-9%]+")


def blank_annotations() -> dict[str, Any]:
    """Return the empty annotation shape used by the gold-set template."""
    return {
        "metadata": {name: None for name in METADATA_FIELDS},
        "methodology": {name: None for name in METHODOLOGY_FIELDS},
        "headline_results": [
            {name: None for name in RESULT_FIELDS},
        ],
        "future_scope": [],
    }


def normalise_text(value: Any) -> str:
    """Case-fold and collapse punctuation/whitespace for loose comparisons."""
    text = "" if value is None else str(value)
    text = text.casefold()
    text = _NON_WORD_RE.sub(" ", text)
    return _SPACE_RE.sub(" ", text).strip()


def as_values(value: Any) -> list[str]:
    """Turn a gold or extracted value into a list of non-empty strings."""
    if value is None:
        return []
    if isinstance(value, (list, tuple, set)):
        return [str(item).strip() for item in value if item is not None and str(item).strip()]
    text = str(value).strip()
    return [text] if text else []


def text_similarity(gold: Any, actual: Any) -> float:
    """Return a 0..1 similarity score after normalisation.

    Token containment is treated as a match so short values such as "BERT"
    still match "BERT-base" while unrelated strings stay distinct.
    """
    left = normalise_text(gold)
    right = normalise_text(actual)
    if not left or not right:
        return 0.0
    if left == right:
        return 1.0
    left_tokens = set(left.split())
    right_tokens = set(right.split())
    if left_tokens and right_tokens:
        if left_tokens <= right_tokens or right_tokens <= left_tokens:
            return 1.0
    return SequenceMatcher(None, left, right).ratio()


def values_match(
    gold: Any,
    actual: Any,
    *,
    threshold: float = DEFAULT_MATCH_THRESHOLD,
) -> bool:
    """Return True when an extracted value agrees with a gold value."""
    if gold is None or actual is None:
        return False
    if (
        isinstance(gold, (int, float))
        and not isinstance(gold, bool)
        and isinstance(actual, (int, float))
        and not isinstance(actual, bool)
    ):
        return abs(float(gold) - float(actual)) <= 1e-9
    return text_similarity(gold, actual) >= threshold


SEARCH_K = 5


def search_query_scores(
    *,
    relevant_ids: Sequence[str],
    ranked_ids: Sequence[str],
    k: int = SEARCH_K,
) -> dict[str, float | int | None]:
    """Score one query with Hit@K and MRR.

    Hit@K is 1 when at least one known relevant paper appears in the top K,
    otherwise 0. MRR is the reciprocal rank of the first relevant paper, or 0
    when no relevant paper appears in the top K.
    """
    if k <= 0:
        raise ValueError("k must be positive")
    if not relevant_ids:
        return {
            "hit_at_k": None,
            "mrr": None,
            "first_relevant_rank": None,
            "hits": 0,
            "relevant_total": 0,
            "k": k,
        }
    relevant = set(relevant_ids)
    top = list(ranked_ids)[:k]
    ranks = [index + 1 for index, item in enumerate(top) if item in relevant]
    first_rank = min(ranks) if ranks else None
    return {
        "hit_at_k": 1.0 if first_rank is not None else 0.0,
        "mrr": (1.0 / first_rank) if first_rank is not None else 0.0,
        "first_relevant_rank": first_rank,
        "hits": len(ranks),
        "relevant_total": len(relevant),
        "k": k,
    }


def _search_block(rows: Sequence[dict[str, Any]]) -> dict[str, Any]:
    if not rows:
        return {"hit_at_5": None, "mrr": None, "scored_queries": 0}
    return {
        "hit_at_5": sum(float(row["hit_at_k"]) for row in rows) / len(rows),
        "mrr": sum(float(row["mrr"]) for row in rows) / len(rows),
        "scored_queries": len(rows),
    }


def aggregate_search(rows: Sequence[dict[str, Any]]) -> dict[str, Any]:
    """Aggregate Hit@5 and MRR, keeping partial queries separate."""
    scorable = [
        row
        for row in rows
        if row.get("status") in {"computed", "partial"} and row.get("hit_at_k") is not None
    ]
    clean = [row for row in scorable if row.get("status") == "computed"]
    partial = [row for row in scorable if row.get("status") == "partial"]
    if not scorable:
        if not rows:
            status = "not_run"
        elif all(row.get("status") == "unannotated" for row in rows):
            status = "unannotated"
        else:
            status = "not_run"
        return {
            "status": status,
            "hit_at_5": None,
            "mrr": None,
            "scored_queries": 0,
            "query_count": len(rows),
            "clean": _search_block([]),
            "partial": _search_block([]),
            "partial_query_ids": [],
        }
    overall = _search_block(scorable)
    return {
        "status": "partial" if partial else "computed",
        **overall,
        "query_count": len(rows),
        "clean": _search_block(clean),
        "partial": _search_block(partial),
        "partial_query_ids": [row.get("query_id") for row in partial],
    }


def _score_block(
    area: str,
    *,
    matched: int,
    gold_total: int,
    extracted_total: int,
) -> dict[str, Any]:
    if gold_total == 0:
        return {
            "area": area,
            "status": "unannotated",
            "matched": 0,
            "gold_items": 0,
            "extracted_items": extracted_total,
            "precision": None,
            "recall": None,
            "agreement": None,
        }
    precision = matched / extracted_total if extracted_total else None
    recall = matched / gold_total if gold_total else None
    if matched == 0:
        f1 = 0.0 if gold_total or extracted_total else None
    elif precision is None or recall is None or precision + recall == 0:
        f1 = None
    else:
        f1 = 2 * precision * recall / (precision + recall)
    return {
        "area": area,
        "status": "computed" if gold_total else "unannotated",
        "matched": matched,
        "gold_items": gold_total,
        "extracted_items": extracted_total,
        "precision": precision,
        "recall": recall,
        "agreement": f1,
    }


def match_values(
    gold_values: Sequence[Any],
    extracted_values: Sequence[Any],
    *,
    threshold: float = DEFAULT_MATCH_THRESHOLD,
) -> dict[str, Any]:
    """One-to-one matching between gold and extracted values."""
    unmatched = list(extracted_values)
    matches: list[dict[str, Any]] = []
    for gold in gold_values:
        best_index: int | None = None
        best_score = 0.0
        for index, actual in enumerate(unmatched):
            score = text_similarity(gold, actual)
            if score > best_score:
                best_index = index
                best_score = score
        if best_index is not None and best_score >= threshold:
            actual = unmatched.pop(best_index)
            matches.append(
                {
                    "gold": gold,
                    "actual": actual,
                    "score": round(best_score, 4),
                    "matched": True,
                }
            )
        else:
            matches.append({"gold": gold, "actual": None, "score": 0.0, "matched": False})
    return {
        "matched": sum(1 for item in matches if item["matched"]),
        "gold_total": len(gold_values),
        "extracted_total": len(extracted_values),
        "items": matches,
    }


def metadata_agreement(
    gold_metadata: dict[str, Any] | None,
    actual_metadata: dict[str, Any] | None,
    *,
    threshold: float = DEFAULT_MATCH_THRESHOLD,
) -> dict[str, Any]:
    """Compare stored paper metadata with hand-annotated metadata."""
    gold_metadata = gold_metadata or {}
    actual_metadata = actual_metadata or {}
    items: list[dict[str, Any]] = []
    for field in METADATA_FIELDS:
        gold = gold_metadata.get(field)
        if gold is None or gold == "" or gold == []:
            continue
        actual = actual_metadata.get(field)
        if field == "authors":
            gold_authors = as_values(gold)
            actual_authors = as_values(actual)
            matched_authors = sum(
                1
                for author in gold_authors
                if any(
                    values_match(author, candidate, threshold=threshold)
                    for candidate in actual_authors
                )
            )
            matched = bool(gold_authors) and matched_authors / len(gold_authors) >= 0.75
            score = matched_authors / len(gold_authors) if gold_authors else 0.0
        else:
            matched = values_match(gold, actual, threshold=threshold)
            score = text_similarity(gold, actual)
        items.append(
            {
                "field": f"metadata.{field}",
                "gold": gold,
                "actual": actual,
                "matched": matched,
                "score": round(score, 4),
            }
        )
    result = _score_block(
        "metadata",
        matched=sum(1 for item in items if item["matched"]),
        gold_total=len(items),
        extracted_total=len(items),
    )
    result["precision"] = None
    result["agreement"] = result["recall"]
    result["items"] = items
    return result


def methodology_agreement(
    gold_methodology: dict[str, Any] | None,
    extracted_fields: Sequence[dict[str, Any]] | None,
    *,
    threshold: float = DEFAULT_MATCH_THRESHOLD,
) -> dict[str, Any]:
    """Compare gold methodology values with extracted named fields."""
    gold_methodology = gold_methodology or {}
    extracted_fields = extracted_fields or []
    gold_values: list[str] = []
    for field in METHODOLOGY_FIELDS:
        gold_values.extend(as_values(gold_methodology.get(field)))
    extracted_values = [
        str(field.get("value"))
        for field in extracted_fields
        if field.get("status") == "found" and field.get("value") not in (None, "")
    ]
    match = match_values(gold_values, extracted_values, threshold=threshold)
    result = _score_block(
        "methodology",
        matched=match["matched"],
        gold_total=match["gold_total"],
        extracted_total=match["extracted_total"],
    )
    result["items"] = match["items"]
    return result


def results_agreement(
    gold_results: Sequence[dict[str, Any]] | None,
    extracted_fields: Sequence[dict[str, Any]] | None,
    *,
    threshold: float = DEFAULT_MATCH_THRESHOLD,
) -> dict[str, Any]:
    """Compare gold headline results with repeated extracted result fields."""
    gold_results = gold_results or []
    extracted_fields = extracted_fields or []

    gold_cells: dict[str, list[Any]] = {field: [] for field in RESULT_FIELDS}
    row_cells: list[list[tuple[str, Any]]] = []
    for row in gold_results:
        cells: list[tuple[str, Any]] = []
        for field in RESULT_FIELDS:
            value = row.get(field)
            if value not in (None, ""):
                cells.append((field, value))
                gold_cells[field].append(value)
        if cells:
            row_cells.append(cells)

    extracted_by_field: dict[str, list[str]] = {field: [] for field in RESULT_FIELD_NAMES.values()}
    for field in extracted_fields:
        name = field.get("name")
        if name not in RESULT_FIELD_NAMES.values():
            continue
        if field.get("status") == "found" and field.get("value") not in (None, ""):
            extracted_by_field[name].append(str(field["value"]))

    matched = 0
    gold_total = 0
    extracted_total = 0
    items: list[dict[str, Any]] = []
    for field in RESULT_FIELDS:
        field_match = match_values(
            gold_cells[field],
            extracted_by_field[RESULT_FIELD_NAMES[field]],
            threshold=threshold,
        )
        matched += field_match["matched"]
        gold_total += field_match["gold_total"]
        extracted_total += field_match["extracted_total"]
        items.extend(field_match["items"])

    result = _score_block(
        "results",
        matched=matched,
        gold_total=gold_total,
        extracted_total=extracted_total,
    )
    result["items"] = items

    rows_matched = 0
    for cells in row_cells:
        matched_cells = 0
        for field, value in cells:
            candidates = extracted_by_field[RESULT_FIELD_NAMES[field]]
            if any(values_match(value, candidate, threshold=threshold) for candidate in candidates):
                matched_cells += 1
        if matched_cells == len(cells):
            rows_matched += 1
    result["rows_matched"] = rows_matched
    result["rows_total"] = len(row_cells)
    result["row_agreement"] = rows_matched / len(row_cells) if row_cells else None
    return result


def future_scope_agreement(
    gold_statements: Sequence[Any] | None,
    extracted_statements: Sequence[Any] | None,
    *,
    threshold: float = DEFAULT_MATCH_THRESHOLD,
) -> dict[str, Any]:
    """Compare future-scope statements and flag the human relevance rating."""
    gold_statements = gold_statements or []
    gold_text: list[str] = []
    relevance: list[Any] = []
    relevance_by_text: dict[str, Any] = {}
    for item in gold_statements:
        if isinstance(item, dict):
            text = next((item.get(key) for key in FUTURE_SCOPE_KEYS if item.get(key)), "")
            rating = item.get("human_relevance")
            relevance.append(rating)
        else:
            text = item
            rating = None
            relevance.append(None)
        if text:
            gold_text.append(str(text))
            relevance_by_text[str(text)] = rating
    rated = sum(1 for rating in relevance if rating is not None)
    rating_status = "rated" if gold_text and rated == len(gold_text) else "requires_human"

    extracted_text: list[str] = []
    if extracted_statements is not None:
        for item in extracted_statements:
            if isinstance(item, dict):
                text = next((item.get(key) for key in FUTURE_SCOPE_KEYS if item.get(key)), "")
            else:
                text = item
            if text:
                extracted_text.append(str(text))

    if not gold_text:
        return {
            "area": "future_scope",
            "status": "unannotated",
            "matched": 0,
            "gold_items": 0,
            "extracted_items": len(extracted_text),
            "precision": None,
            "recall": None,
            "agreement": None,
            "human_relevance": [],
            "rating_status": "unannotated",
            "items": [],
        }
    if extracted_statements is None:
        return {
            "area": "future_scope",
            "status": "not_available",
            "matched": 0,
            "gold_items": len(gold_text),
            "extracted_items": 0,
            "precision": None,
            "recall": None,
            "agreement": None,
            "human_relevance": relevance,
            "rating_status": rating_status,
            "reason": "Future-scope extraction did not run for this paper.",
            "items": [],
        }

    match = match_values(gold_text, extracted_text, threshold=threshold)
    result = _score_block(
        "future_scope",
        matched=match["matched"],
        gold_total=match["gold_total"],
        extracted_total=match["extracted_total"],
    )
    for item in match["items"]:
        item["human_relevance"] = relevance_by_text.get(item.get("gold"))
    result["items"] = match["items"]
    result["human_relevance"] = relevance
    result["rating_status"] = rating_status
    return result


def annotation_stats(annotations: dict[str, Any] | None) -> dict[str, int | bool]:
    """Count how many gold annotation values are present."""
    annotations = annotations or {}
    metadata = annotations.get("metadata") or {}
    methodology = annotations.get("methodology") or {}
    headline_results = annotations.get("headline_results") or []
    future_scope = annotations.get("future_scope") or []

    metadata_count = sum(
        1 for field in METADATA_FIELDS if metadata.get(field) not in (None, "", [])
    )
    methodology_count = sum(
        1 for field in METHODOLOGY_FIELDS if methodology.get(field) not in (None, "", [])
    )
    result_cells = sum(
        1 for row in headline_results for field in RESULT_FIELDS if row.get(field) not in (None, "")
    )
    future_count = 0
    for item in future_scope:
        if isinstance(item, dict):
            text = next((item.get(key) for key in FUTURE_SCOPE_KEYS if item.get(key)), "")
        else:
            text = item
        if text:
            future_count += 1
    total = metadata_count + methodology_count + result_cells + future_count
    return {
        "papers_annotated": total > 0,
        "metadata_values": metadata_count,
        "methodology_values": methodology_count,
        "result_cells": result_cells,
        "future_scope_statements": future_count,
        "total_values": total,
    }


def extraction_agreement(
    annotations: dict[str, Any] | None,
    actual: dict[str, Any] | None,
    *,
    threshold: float = DEFAULT_MATCH_THRESHOLD,
) -> dict[str, Any]:
    """Compare one paper's live extraction with its gold annotations."""
    annotations = annotations or blank_annotations()
    actual = actual or {}
    metadata = metadata_agreement(
        annotations.get("metadata"), actual.get("metadata"), threshold=threshold
    )
    methodology = methodology_agreement(
        annotations.get("methodology"),
        actual.get("methodology"),
        threshold=threshold,
    )
    results = results_agreement(
        annotations.get("headline_results"),
        actual.get("results"),
        threshold=threshold,
    )
    future_scope = future_scope_agreement(
        annotations.get("future_scope"),
        actual.get("future_scope"),
        threshold=threshold,
    )
    areas = {
        "metadata": metadata,
        "methodology": methodology,
        "results": results,
        "future_scope": future_scope,
    }
    annotated_areas = [area for area in areas.values() if area["gold_items"] > 0]
    available_areas = [
        area for area in annotated_areas if area["status"] in {"computed", "partial"}
    ]
    if not annotated_areas:
        status = "unannotated"
    elif len(available_areas) < len(annotated_areas):
        status = "partial"
    else:
        status = "computed"

    overall = _score_block(
        "overall",
        matched=sum(area["matched"] for area in areas.values()),
        gold_total=sum(area["gold_items"] for area in areas.values()),
        extracted_total=sum(area["extracted_items"] for area in areas.values()),
    )
    overall["status"] = status
    return {
        "status": status,
        "annotation_stats": annotation_stats(annotations),
        "areas": areas,
        "overall": overall,
    }


def _aggregate_areas(per_paper: Sequence[dict[str, Any]]) -> dict[str, Any]:
    aggregated: dict[str, Any] = {}
    for name in ("metadata", "methodology", "results", "future_scope"):
        active = [
            (item, (item.get("areas") or {}).get(name) or {})
            for item in per_paper
            if int(((item.get("areas") or {}).get(name) or {}).get("gold_items") or 0) > 0
        ]
        if not active:
            aggregated[name] = _score_block(
                name,
                matched=0,
                gold_total=0,
                extracted_total=0,
            )
            continue
        block = _score_block(
            name,
            matched=sum(int(area.get("matched") or 0) for _, area in active),
            gold_total=sum(int(area.get("gold_items") or 0) for _, area in active),
            extracted_total=sum(int(area.get("extracted_items") or 0) for _, area in active),
        )
        statuses = {area.get("status") for _, area in active}
        if statuses == {"not_available"}:
            block["status"] = "not_available"
        elif "not_available" in statuses or "unannotated" in statuses:
            block["status"] = "partial"
        else:
            block["status"] = "computed"
        aggregated[name] = block
    return aggregated


def _per_paper_summary(per_paper: Sequence[dict[str, Any]]) -> list[dict[str, Any]]:
    return [
        {
            "paper_key": item.get("paper_key"),
            "status": item.get("status"),
            "overall": item.get("overall"),
            "areas": {
                name: {
                    "status": area.get("status"),
                    "matched": area.get("matched"),
                    "gold_items": area.get("gold_items"),
                    "extracted_items": area.get("extracted_items"),
                    "precision": area.get("precision"),
                    "recall": area.get("recall"),
                    "agreement": area.get("agreement"),
                    "human_relevance": area.get("human_relevance"),
                    "rating_status": area.get("rating_status"),
                }
                for name, area in (item.get("areas") or {}).items()
            },
        }
        for item in per_paper
    ]


def aggregate_extraction_agreements(
    per_paper: Sequence[dict[str, Any]],
) -> dict[str, Any]:
    """Aggregate per-paper extraction agreement into one result."""
    annotated = [item for item in per_paper if item.get("status") in {"computed", "partial"}]
    if not annotated:
        return {
            "status": "unannotated",
            "papers_annotated": 0,
            "papers_total": len(per_paper),
            "overall": None,
            "areas": _aggregate_areas(per_paper),
            "per_paper": _per_paper_summary(per_paper),
            "unannotated_papers": [item.get("paper_key") for item in per_paper],
        }
    matched = sum(int(item["overall"]["matched"]) for item in annotated)
    gold_total = sum(int(item["overall"]["gold_items"]) for item in annotated)
    extracted_total = sum(int(item["overall"]["extracted_items"]) for item in annotated)
    overall = _score_block(
        "overall",
        matched=matched,
        gold_total=gold_total,
        extracted_total=extracted_total,
    )
    overall["status"] = (
        "partial" if any(item.get("status") == "partial" for item in annotated) else "computed"
    )
    return {
        "status": overall["status"],
        "papers_annotated": len(annotated),
        "papers_total": len(per_paper),
        "overall": overall,
        "areas": _aggregate_areas(per_paper),
        "per_paper": _per_paper_summary(per_paper),
        "unannotated_papers": [
            item.get("paper_key") for item in per_paper if item.get("status") == "unannotated"
        ],
    }
