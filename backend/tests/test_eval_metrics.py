from __future__ import annotations

import csv
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from eval.annotations import apply_annotations, load_annotation_csv  # noqa: E402
from eval.metrics import (  # noqa: E402
    aggregate_extraction_agreements,
    aggregate_search,
    blank_annotations,
    extraction_agreement,
    precision_at_k,
    recall_at_k,
)


def test_precision_and_recall_at_k():
    relevant = ["a", "b"]
    retrieved = ["x", "a", "y", "b"]

    assert precision_at_k(relevant, retrieved, 4) == 0.5
    assert recall_at_k(relevant, retrieved, 4) == 1.0
    assert precision_at_k(relevant, retrieved, 2) == 0.5
    assert recall_at_k(relevant, retrieved, 2) == 0.5


def test_aggregate_search_marks_unannotated():
    result = aggregate_search(
        [
            {
                "status": "unannotated",
                "precision_at_k": None,
                "recall_at_k": None,
            }
        ]
    )

    assert result["status"] == "unannotated"
    assert result["precision_at_k"] is None


def test_extraction_agreement_unannotated():
    result = extraction_agreement(blank_annotations(), {"metadata": {}})

    assert result["status"] == "unannotated"
    assert result["overall"]["gold_items"] == 0
    assert result["areas"]["methodology"]["status"] == "unannotated"


def test_extraction_agreement_computes_matches():
    annotations = blank_annotations()
    annotations["metadata"]["title"] = "Attention Is All You Need"
    annotations["methodology"]["architecture"] = "Transformer"
    annotations["headline_results"] = [
        {
            "dataset": "WMT 2014",
            "metric": "BLEU",
            "value": "28.4",
            "baseline": "GNMT",
        }
    ]
    actual = {
        "metadata": {"title": "Attention Is All You Need"},
        "methodology": [{"name": "architecture", "status": "found", "value": "Transformer"}],
        "results": [
            {"name": "dataset", "status": "found", "value": "WMT 2014"},
            {"name": "metric", "status": "found", "value": "BLEU"},
            {"name": "result", "status": "found", "value": "28.4"},
            {"name": "baseline", "status": "found", "value": "GNMT"},
        ],
    }

    result = extraction_agreement(annotations, actual)

    assert result["status"] == "computed"
    assert result["overall"]["agreement"] == 1.0
    assert result["areas"]["results"]["rows_matched"] == 1


def test_future_scope_requires_human_rating_when_extractor_missing():
    annotations = blank_annotations()
    annotations["future_scope"] = [{"text": "Scale to longer documents."}]

    result = extraction_agreement(annotations, {"future_scope": None})

    assert result["status"] == "partial"
    assert result["areas"]["future_scope"]["status"] == "not_available"
    assert result["areas"]["future_scope"]["rating_status"] == "requires_human"


def test_aggregate_extraction_agreements_keeps_unannotated_papers_visible():
    annotations = blank_annotations()
    annotations["methodology"]["algorithm"] = "BERT"
    first = extraction_agreement(
        annotations,
        {"methodology": [{"name": "algorithm", "status": "found", "value": "BERT"}]},
    )
    first["paper_key"] = "paper-one"
    second = extraction_agreement(blank_annotations(), {})
    second["paper_key"] = "paper-two"

    result = aggregate_extraction_agreements([first, second])

    assert result["status"] == "computed"
    assert result["papers_annotated"] == 1
    assert result["papers_total"] == 2
    assert result["unannotated_papers"] == ["paper-two"]


def test_annotation_csv_overlays_non_empty_cells(tmp_path: Path):
    path = tmp_path / "annotations.csv"
    columns = [
        "paper_key",
        "category",
        "arxiv_id",
        "metadata_title",
        "metadata_authors",
        "metadata_year",
        "metadata_venue",
        "methodology_algorithm",
        "methodology_architecture",
        "methodology_hyperparameter",
        "methodology_training_setup",
        "result_1_dataset",
        "result_1_metric",
        "result_1_value",
        "result_1_baseline",
        "result_2_dataset",
        "result_2_metric",
        "result_2_value",
        "result_2_baseline",
        "result_3_dataset",
        "result_3_metric",
        "result_3_value",
        "result_3_baseline",
        "future_scope_1",
        "future_scope_1_relevance",
        "future_scope_2",
        "future_scope_2_relevance",
        "future_scope_3",
        "future_scope_3_relevance",
        "notes",
    ]
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=columns)
        writer.writeheader()
        writer.writerow(
            {
                "paper_key": "cv-resnet",
                "category": "computer_vision",
                "arxiv_id": "1512.03385",
                "metadata_title": "Deep Residual Learning for Image Recognition",
                "metadata_authors": "Kaiming He; Xiangyu Zhang",
                "metadata_year": "2016",
                "methodology_algorithm": "ResNet",
                "result_1_dataset": "ImageNet",
                "result_1_metric": "top-5 error",
                "result_1_value": "3.57%",
                "future_scope_1": "Improve depth.",
                "future_scope_1_relevance": "4",
            }
        )

    overrides = load_annotation_csv(path)
    papers = [{"paper_key": "cv-resnet", "annotations": blank_annotations()}]
    changed = apply_annotations(papers, overrides)

    assert changed == 1
    annotations = papers[0]["annotations"]
    assert annotations["metadata"]["authors"] == ["Kaiming He", "Xiangyu Zhang"]
    assert annotations["metadata"]["year"] == 2016
    assert annotations["methodology"]["algorithm"] == "ResNet"
    assert annotations["headline_results"][0]["value"] == "3.57%"
    assert annotations["future_scope"][0]["human_relevance"] == 4
