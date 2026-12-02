"""Load human-written annotations from the CSV template."""

from __future__ import annotations

import csv
from pathlib import Path
from typing import Any

from eval.metrics import blank_annotations


def _text(row: dict[str, str], key: str) -> str | None:
    value = (row.get(key) or "").strip()
    return value or None


def _year(row: dict[str, str]) -> int | None:
    value = _text(row, "metadata_year")
    if value is None:
        return None
    try:
        return int(value)
    except ValueError as exc:
        raise ValueError(f"metadata_year must be an integer, got {value!r}") from exc


def _authors(row: dict[str, str]) -> list[str] | None:
    value = _text(row, "metadata_authors")
    if value is None:
        return None
    authors = [item.strip() for item in value.split(";") if item.strip()]
    return authors or None


def _relevance(value: str | None) -> int | float | str | None:
    if value is None:
        return None
    try:
        number = float(value)
    except ValueError:
        return value
    return int(number) if number.is_integer() else number


def load_annotation_csv(path: Path) -> dict[str, dict[str, Any]]:
    """Read the annotation template and return per-paper annotation objects.

    Only non-empty cells are included. Blank cells stay absent, which the
    manifest treats as null/unannotated.
    """
    overrides: dict[str, dict[str, Any]] = {}
    with path.open("r", encoding="utf-8", newline="") as handle:
        reader = csv.DictReader(handle)
        if reader.fieldnames is None:
            raise ValueError("annotation CSV has no header")
        required = {"paper_key", "category", "arxiv_id"}
        missing = required - set(reader.fieldnames)
        if missing:
            raise ValueError(f"annotation CSV is missing columns: {sorted(missing)}")
        for row in reader:
            paper_key = _text(row, "paper_key")
            if paper_key is None:
                continue
            annotations = blank_annotations()

            title = _text(row, "metadata_title")
            authors = _authors(row)
            year = _year(row)
            venue = _text(row, "metadata_venue")
            annotations["metadata"].update(
                {"title": title, "authors": authors, "year": year, "venue": venue}
            )

            for field in ("algorithm", "architecture", "hyperparameter", "training_setup"):
                annotations["methodology"][field] = _text(row, f"methodology_{field}")

            result_rows: list[dict[str, Any]] = []
            for index in range(1, 4):
                result = {
                    field: _text(row, f"result_{index}_{field}")
                    for field in ("dataset", "metric", "value", "baseline")
                }
                if any(value is not None for value in result.values()):
                    result_rows.append(result)
            annotations["headline_results"] = result_rows

            future_scope: list[dict[str, Any]] = []
            for index in range(1, 4):
                text = _text(row, f"future_scope_{index}")
                if text is None:
                    continue
                future_scope.append(
                    {
                        "text": text,
                        "human_relevance": _relevance(
                            _text(row, f"future_scope_{index}_relevance")
                        ),
                    }
                )
            annotations["future_scope"] = future_scope

            overrides[paper_key] = {
                "annotations": annotations,
                "notes": _text(row, "notes"),
            }
    return overrides


def apply_annotations(
    papers: list[dict[str, Any]],
    overrides: dict[str, dict[str, Any]],
) -> int:
    """Overlay CSV annotations onto manifest papers. Return papers changed."""
    changed = 0
    for paper in papers:
        override = overrides.get(paper.get("paper_key", ""))
        if override is None:
            continue
        paper["annotations"] = override["annotations"]
        if override.get("notes") is not None:
            paper["notes"] = override["notes"]
        changed += 1
    return changed
