from __future__ import annotations

import csv
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from eval.annotations import apply_annotations, load_annotation_csv  # noqa: E402
from eval.human_review import (  # noqa: E402
    build_review_rows,
    score_reviews,
    write_review_csv,
)
from eval.metrics import (  # noqa: E402
    aggregate_extraction_agreements,
    aggregate_search,
    blank_annotations,
    extraction_agreement,
    search_query_scores,
)


def test_hit_at_5_and_mrr():
    relevant = ["a", "b"]
    retrieved = ["x", "y", "a", "z", "b", "late"]

    scores = search_query_scores(relevant_ids=relevant, ranked_ids=retrieved)

    assert scores["hit_at_k"] == 1.0
    assert scores["first_relevant_rank"] == 3
    assert scores["mrr"] == 1 / 3
    assert scores["hits"] == 2

    miss = search_query_scores(
        relevant_ids=["a"],
        ranked_ids=["x", "y", "z", "u", "v", "a"],
    )
    assert miss["hit_at_k"] == 0.0
    assert miss["mrr"] == 0.0
    assert miss["first_relevant_rank"] is None


def test_aggregate_search_marks_unannotated_and_separates_partial():
    unannotated = aggregate_search(
        [
            {
                "status": "unannotated",
                "hit_at_k": None,
                "mrr": None,
            }
        ]
    )
    assert unannotated["status"] == "unannotated"
    assert unannotated["hit_at_5"] is None

    result = aggregate_search(
        [
            {"status": "computed", "hit_at_k": 1.0, "mrr": 1.0, "query_id": "clean"},
            {"status": "partial", "hit_at_k": 0.0, "mrr": 0.0, "query_id": "partial"},
        ]
    )
    assert result["hit_at_5"] == 0.5
    assert result["mrr"] == 0.5
    assert result["partial"]["hit_at_5"] == 0.0
    assert result["partial"]["scored_queries"] == 1
    assert result["partial_query_ids"] == ["partial"]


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


def test_human_review_sampling_and_agreement(tmp_path: Path):
    result = {
        "metrics": {
            "citation_support": {
                "raw_model": {
                    "details": [
                        {
                            "claim_id": f"claim-{index}",
                            "paper_key": "paper",
                            "task": "results",
                            "field": "result",
                            "value": f"value-{index}",
                            "excerpts": [f"excerpt-{index}"],
                            "support": index % 2 == 0,
                        }
                        for index in range(5)
                    ]
                }
            }
        }
    }
    rows = build_review_rows(result, limit=3, seed=1)
    assert len(rows) == 3
    assert all(row["human_verdict"] == "" for row in rows)
    assert {row["judge_verdict"] for row in rows} <= {"supported", "unsupported"}

    path = tmp_path / "review.csv"
    write_review_csv(rows, path)
    for row in rows:
        row["human_verdict"] = row["judge_verdict"]
    write_review_csv(rows, path)
    report = score_reviews(path)

    assert report["status"] == "computed"
    assert report["labeled_rows"] == 3
    assert report["agreement"] == 1.0
    assert report["cohen_kappa"] == 1.0


def test_future_scope_recall_and_human_relevance_column():
    annotations = blank_annotations()
    annotations["future_scope"] = [
        {"text": "Scale to longer documents.", "human_relevance": 4},
        {"text": "Try multimodal input.", "human_relevance": 2},
    ]
    actual = {
        "future_scope": [
            {"text": "Scale to longer documents.", "type": "explicit_future_work"},
            {"text": "An unrelated statement.", "type": "limitation"},
        ]
    }

    result = extraction_agreement(annotations, actual)
    area = result["areas"]["future_scope"]

    assert area["status"] == "computed"
    assert area["recall"] == 0.5
    assert area["matched"] == 1
    assert area["human_relevance"] == [4, 2]
    assert area["rating_status"] == "rated"
    assert area["items"][0]["human_relevance"] == 4


def test_future_scope_empty_gold_is_unannotated():
    result = extraction_agreement(
        blank_annotations(),
        {"future_scope": [{"text": "Scale to longer documents."}]},
    )
    area = result["areas"]["future_scope"]

    assert area["status"] == "unannotated"
    assert area["rating_status"] == "unannotated"
    assert area["extracted_items"] == 1
    assert area["human_relevance"] == []
    assert area["recall"] is None


def test_future_scope_requires_relevance_rating_when_gold_exists():
    annotations = blank_annotations()
    annotations["future_scope"] = [{"text": "Scale to longer documents."}]
    result = extraction_agreement(
        annotations,
        {"future_scope": [{"text": "Scale to longer documents."}]},
    )
    area = result["areas"]["future_scope"]

    assert area["status"] == "computed"
    assert area["recall"] == 1.0
    assert area["rating_status"] == "requires_human"


def test_report_shows_future_scope_recall_and_relevance_column():
    from eval.report import build_markdown

    result = {
        "run_id": "test-run",
        "mode": "sample",
        "metrics": {
            "future_scope": {
                "status": "unannotated",
                "matched": 0,
                "gold_items": 0,
                "extracted_items": 1,
                "recall": None,
                "papers": [
                    {
                        "paper_key": "demo-transformer",
                        "extraction_status": "computed",
                        "gold_items": 0,
                        "extracted_items": 1,
                        "matched": 0,
                        "recall": None,
                        "human_relevance": [],
                        "rating_status": "unannotated",
                        "items": [
                            {
                                "text": "Future work should address efficient attention.",
                                "type": "explicit_future_work",
                                "confidence": "high",
                            }
                        ],
                        "matches": [],
                    }
                ],
            }
        },
    }

    markdown = build_markdown(result)

    assert "Future-scope recall" in markdown
    assert "Human relevance" in markdown
    assert "UNANNOTATED" in markdown
    assert "explicit_future_work" in markdown
