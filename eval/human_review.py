"""Sample citation claims for human review and score judge-human agreement.

Usage:
    python -m eval.human_review
    python -m eval.human_review --score

The sample command reads an evaluation result (default: eval/results/sample.json)
and writes eval/human_review.csv with a blank human_verdict column. Fill that
column with supported/unsupported, then run --score.
"""

from __future__ import annotations

import argparse
import csv
import json
import random
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_INPUT = ROOT / "eval" / "results" / "sample.json"
DEFAULT_CSV = ROOT / "eval" / "human_review.csv"
DEFAULT_REPORT = ROOT / "eval" / "results" / "human_review.json"
COLUMNS = (
    "claim_id",
    "paper_key",
    "task",
    "field",
    "claim",
    "excerpt",
    "judge_verdict",
    "human_verdict",
    "notes",
)
TRUE_VALUES = {"1", "true", "yes", "y", "supported", "support", "pass", "accept"}
FALSE_VALUES = {"0", "false", "no", "n", "unsupported", "reject", "fail"}


def _citation_block(result: dict[str, Any]) -> dict[str, Any]:
    citation = (result.get("metrics") or {}).get("citation_support") or {}
    return citation.get("raw_model") or citation.get("filtered") or citation


def judge_verdict(value: Any) -> str:
    if value is True:
        return "supported"
    if value is False:
        return "unsupported"
    return "not_judged"


def build_review_rows(
    result: dict[str, Any],
    *,
    limit: int = 30,
    seed: int = 0,
) -> list[dict[str, str]]:
    """Pick a deterministic sample of judged or rejected claims."""
    details = _citation_block(result).get("details") or []
    candidates = [
        item
        for item in details
        if item.get("claim_id") and item.get("value") and item.get("excerpts")
    ]
    candidates.sort(key=lambda item: str(item.get("claim_id")))
    if len(candidates) > limit:
        candidates = random.Random(seed).sample(candidates, limit)
        candidates.sort(key=lambda item: str(item.get("claim_id")))
    rows: list[dict[str, str]] = []
    for item in candidates:
        rows.append(
            {
                "claim_id": str(item.get("claim_id")),
                "paper_key": str(item.get("paper_key") or ""),
                "task": str(item.get("task") or ""),
                "field": str(item.get("field") or ""),
                "claim": str(item.get("value") or ""),
                "excerpt": " | ".join(str(excerpt) for excerpt in item.get("excerpts") or []),
                "judge_verdict": judge_verdict(item.get("support")),
                "human_verdict": "",
                "notes": "",
            }
        )
    return rows


def write_review_csv(rows: list[dict[str, str]], path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8-sig", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=COLUMNS)
        writer.writeheader()
        writer.writerows(rows)


def parse_human_verdict(value: str | None) -> bool | None:
    text = (value or "").strip().lower()
    if text in TRUE_VALUES:
        return True
    if text in FALSE_VALUES:
        return False
    return None


def _kappa(confusion: dict[str, int], total: int) -> float | None:
    if total == 0:
        return None
    judge_positive = confusion["true_positive"] + confusion["false_positive"]
    human_positive = confusion["true_positive"] + confusion["false_negative"]
    judge_negative = total - judge_positive
    human_negative = total - human_positive
    observed = (confusion["true_positive"] + confusion["true_negative"]) / total
    expected = (judge_positive / total) * (human_positive / total) + (judge_negative / total) * (
        human_negative / total
    )
    if expected >= 1.0:
        return None
    return (observed - expected) / (1.0 - expected)


def score_reviews(path: Path) -> dict[str, Any]:
    """Compare judge_verdict with filled human_verdict values."""
    confusion = {
        "true_positive": 0,
        "false_positive": 0,
        "true_negative": 0,
        "false_negative": 0,
    }
    total = 0
    labeled = 0
    skipped = 0
    with path.open("r", encoding="utf-8-sig", newline="") as handle:
        reader = csv.DictReader(handle)
        for row in reader:
            total += 1
            judge = parse_human_verdict(row.get("judge_verdict"))
            human = parse_human_verdict(row.get("human_verdict"))
            if judge is None or human is None:
                skipped += 1
                continue
            labeled += 1
            if judge and human:
                confusion["true_positive"] += 1
            elif judge and not human:
                confusion["false_positive"] += 1
            elif not judge and human:
                confusion["false_negative"] += 1
            else:
                confusion["true_negative"] += 1
    agreement = (
        (confusion["true_positive"] + confusion["true_negative"]) / labeled if labeled else None
    )
    judge_positive = confusion["true_positive"] + confusion["false_positive"]
    human_positive = confusion["true_positive"] + confusion["false_negative"]
    precision = confusion["true_positive"] / judge_positive if judge_positive else None
    recall = confusion["true_positive"] / human_positive if human_positive else None
    return {
        "status": "computed" if labeled else "unannotated",
        "total_rows": total,
        "labeled_rows": labeled,
        "skipped_rows": skipped,
        "agreement": agreement,
        "cohen_kappa": _kappa(confusion, labeled),
        "judge_precision": precision,
        "judge_recall": recall,
        "confusion": confusion,
    }


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Human review of citation claims.")
    parser.add_argument("--input", type=Path, default=DEFAULT_INPUT)
    parser.add_argument("--output", type=Path, default=DEFAULT_CSV)
    parser.add_argument("--report", type=Path, default=DEFAULT_REPORT)
    parser.add_argument("--n", type=int, default=30)
    parser.add_argument("--seed", type=int, default=0)
    parser.add_argument(
        "--score",
        action="store_true",
        help="Score the filled CSV instead of writing a new sample.",
    )
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    if args.score:
        if not args.output.exists():
            raise SystemExit(f"review CSV not found: {args.output}")
        report = score_reviews(args.output)
        args.report.parent.mkdir(parents=True, exist_ok=True)
        args.report.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
        print(json.dumps(report, indent=2))
        print(f"wrote {args.report}")
        return 0

    if not args.input.exists():
        raise SystemExit(f"evaluation result not found: {args.input}")
    result = json.loads(args.input.read_text(encoding="utf-8"))
    rows = build_review_rows(result, limit=args.n, seed=args.seed)
    write_review_csv(rows, args.output)
    print(f"wrote {len(rows)} claims to {args.output}")
    print("Fill human_verdict with supported or unsupported, then run --score.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
