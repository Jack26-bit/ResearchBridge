"""Record and summarize two-condition controlled experiment runs (docs 9.3)."""

from __future__ import annotations

import argparse
import csv
import json
import random
import secrets
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

DIR = Path(__file__).resolve().parent
RESULTS_DIR = DIR / "results"
RUNS_FILE = RESULTS_DIR / "runs.json"
BLIND_PACKET = RESULTS_DIR / "blind_packet.json"
BLIND_CSV = RESULTS_DIR / "blind_scores.csv"
SUMMARY_MD = RESULTS_DIR / "summary.md"

SCORE_FIELDS = (
    "run_id",
    "task_id",
    "reviewer",
    "accuracy_score",
    "citation_score",
    "decision_score",
    "notes",
)


def _load_runs() -> list[dict[str, Any]]:
    if not RUNS_FILE.exists():
        return []
    return json.loads(RUNS_FILE.read_text(encoding="utf-8"))


def _save_runs(runs: list[dict[str, Any]]) -> None:
    RESULTS_DIR.mkdir(parents=True, exist_ok=True)
    RUNS_FILE.write_text(json.dumps(runs, indent=2) + "\n", encoding="utf-8")


def cmd_log(args: argparse.Namespace) -> None:
    runs = _load_runs()
    response_text = Path(args.response_file).read_text(encoding="utf-8")
    run = {
        "run_id": secrets.token_hex(4),
        "task_id": args.task_id,
        "condition": args.condition,
        "duration_seconds": args.duration_seconds,
        "model": args.model,
        "recorded_at": datetime.now(UTC).isoformat(),
        "response": response_text,
    }
    runs.append(run)
    _save_runs(runs)
    print(
        f"Logged run {run['run_id']} ({args.task_id}, {args.condition}, "
        f"{args.duration_seconds:.1f}s)"
    )


def cmd_export_blind(args: argparse.Namespace) -> None:
    runs = _load_runs()
    if not runs:
        print("No runs logged yet.")
        return
    shuffled = list(runs)
    random.Random(args.seed).shuffle(shuffled)
    packet = [
        {
            "run_id": r["run_id"],
            "task_id": r["task_id"],
            "duration_seconds": r["duration_seconds"],
            "response": r["response"],
        }
        for r in shuffled
    ]
    RESULTS_DIR.mkdir(parents=True, exist_ok=True)
    BLIND_PACKET.write_text(json.dumps(packet, indent=2) + "\n", encoding="utf-8")
    with BLIND_CSV.open("w", encoding="utf-8-sig", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=SCORE_FIELDS)
        writer.writeheader()
        for r in shuffled:
            writer.writerow(
                {
                    "run_id": r["run_id"],
                    "task_id": r["task_id"],
                    "reviewer": "",
                    "accuracy_score": "",
                    "citation_score": "",
                    "decision_score": "",
                    "notes": "",
                }
            )
    print(f"Wrote {len(packet)} blinded runs to {BLIND_PACKET} and {BLIND_CSV}")


def cmd_summarize(_: argparse.Namespace) -> None:
    runs = {r["run_id"]: r for r in _load_runs()}
    if not BLIND_CSV.exists():
        print("No blind_scores.csv found.")
        return
    by_cond: dict[str, list[dict[str, float]]] = {"ordinary_web": [], "researchbridge": []}
    with BLIND_CSV.open("r", encoding="utf-8-sig", newline="") as handle:
        for row in csv.DictReader(handle):
            run = runs.get(row["run_id"])
            if not run or not row["accuracy_score"].strip():
                continue
            by_cond.setdefault(run["condition"], []).append(
                {
                    "duration": float(run["duration_seconds"]),
                    "accuracy": float(row["accuracy_score"]),
                    "citation": float(row["citation_score"]),
                    "decision": float(row["decision_score"]),
                }
            )

    lines = [
        "# Controlled Experiment Summary",
        "",
        "| Condition | N | Mean Time (s) | Mean Accuracy (0-3) | "
        "Mean Citation (0-3) | Mean Decision (1-5) |",
        "| --- | ---: | ---: | ---: | ---: | ---: |",
    ]
    for cond in ("ordinary_web", "researchbridge"):
        items = by_cond.get(cond, [])
        if not items:
            lines.append(f"| {cond} | 0 | UNANNOTATED | UNANNOTATED | UNANNOTATED | UNANNOTATED |")
            continue
        n = len(items)
        mean_duration = sum(x["duration"] for x in items) / n
        mean_accuracy = sum(x["accuracy"] for x in items) / n
        mean_citation = sum(x["citation"] for x in items) / n
        mean_decision = sum(x["decision"] for x in items) / n
        lines.append(
            f"| {cond} | {n} | {mean_duration:.1f} | {mean_accuracy:.2f} | "
            f"{mean_citation:.2f} | {mean_decision:.2f} |"
        )
    RESULTS_DIR.mkdir(parents=True, exist_ok=True)
    SUMMARY_MD.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"Wrote {SUMMARY_MD}")


def main() -> None:
    parser = argparse.ArgumentParser(description="Controlled experiment recorder")
    sub = parser.add_subparsers(dest="command", required=True)

    p_log = sub.add_parser("log", help="Log a single condition run")
    p_log.add_argument("--task-id", required=True)
    p_log.add_argument("--condition", choices=["ordinary_web", "researchbridge"], required=True)
    p_log.add_argument("--duration-seconds", type=float, required=True)
    p_log.add_argument("--response-file", required=True)
    p_log.add_argument("--model", default="unknown")
    p_log.set_defaults(func=cmd_log)

    p_blind = sub.add_parser("export-blind", help="Export blinded review packet and CSV")
    p_blind.add_argument("--seed", type=int, default=42)
    p_blind.set_defaults(func=cmd_export_blind)

    p_sum = sub.add_parser("summarize", help="Unblind scores and write summary.md")
    p_sum.set_defaults(func=cmd_summarize)

    args = parser.parse_args()
    args.func(args)


if __name__ == "__main__":
    main()
