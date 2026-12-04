from __future__ import annotations

import json
import re
from dataclasses import dataclass
from typing import Any

from app.errors import ExtractionFailedError
from app.llm.base import LLMProvider
from app.llm.prompts import METHODOLOGY_FIELDS, RESULTS_FIELDS, SUMMARY_FIELDS

SENTENCE_SPLIT_RE = re.compile(r"(?<=[.!?])\s+|\n+")
TOKEN_RE = re.compile(r"[a-z0-9%]+")
CAPTION_RE = re.compile(r"^(table|figure|algorithm)\s+\d+", re.IGNORECASE)
INSTRUCTION_RE = re.compile(
    r"\b(ignore (all |the )?(previous|above)|disregard (all|previous)|system prompt|"
    r"you must|return json|new instructions)\b",
    re.IGNORECASE,
)
STOPWORDS = {
    "the",
    "a",
    "an",
    "and",
    "or",
    "of",
    "to",
    "in",
    "on",
    "for",
    "is",
    "are",
    "was",
    "were",
    "what",
    "which",
    "how",
    "does",
    "do",
    "did",
    "with",
    "by",
    "from",
    "this",
    "that",
    "paper",
    "according",
}


@dataclass
class Sentence:
    text: str
    chunk_id: str
    section: str
    index: int


FIELD_KEYWORDS: dict[str, tuple[str, ...]] = {
    "problem": (
        "problem",
        "challenge",
        "we address",
        "we study",
        "goal",
        "aim",
        "difficult",
        "however",
        "existing",
    ),
    "method": (
        "we propose",
        "we introduce",
        "we present",
        "our method",
        "our approach",
        "we use",
        "we train",
        "architecture",
    ),
    "algorithm": (
        "algorithm",
        "we propose",
        "we introduce",
        "we use",
        "transformer",
        "model",
    ),
    "architecture": (
        "architecture",
        "encoder",
        "decoder",
        "layers",
        "network",
        "transformer",
        "model",
    ),
    "hyperparameter": (
        "learning rate",
        "batch size",
        "epochs",
        "dropout",
        "heads",
        "layers",
        "dimensions",
        "optimizer",
        "steps",
    ),
    "training_setup": (
        "trained",
        "training",
        "gpu",
        "optimizer",
        "adam",
        "steps",
        "fine-tun",
        "pre-train",
    ),
    "dataset": (
        "dataset",
        "datasets",
        "corpus",
        "benchmark",
        "trained on",
        "evaluated on",
        "data set",
    ),
    "metric": (
        "bleu",
        "accuracy",
        "f1",
        "precision",
        "recall",
        "map",
        "iou",
        "perplexity",
        "wer",
        "auc",
        "score",
    ),
    "metrics": (
        "bleu",
        "accuracy",
        "f1",
        "precision",
        "recall",
        "map",
        "iou",
        "perplexity",
        "wer",
        "auc",
        "score",
    ),
    "result": (
        "outperform",
        "improve",
        "achiev",
        "result",
        "performance",
        "bleu",
        "accuracy",
        "f1",
        "score",
        "state-of-the-art",
    ),
    "results": (
        "outperform",
        "improve",
        "achiev",
        "result",
        "performance",
        "bleu",
        "accuracy",
        "f1",
        "score",
        "state-of-the-art",
    ),
    "baseline": (
        "baseline",
        "compared",
        "outperform",
        "state-of-the-art",
        "than",
        "previous",
    ),
    "limitations": (
        "limitation",
        "future work",
        "future research",
        "however",
        "constraint",
        "challenge",
        "fail",
        "not",
    ),
}

PREFERRED_SECTIONS: dict[str, tuple[str, ...]] = {
    "problem": ("abstract", "introduction"),
    "method": ("method", "abstract", "introduction"),
    "algorithm": ("method", "abstract"),
    "architecture": ("method", "abstract"),
    "hyperparameter": ("method", "experiments"),
    "training_setup": ("experiments", "method"),
    "dataset": ("experiments", "results", "method"),
    "metric": ("results", "experiments"),
    "metrics": ("results", "experiments"),
    "result": ("results", "experiments"),
    "results": ("results", "experiments"),
    "baseline": ("results", "experiments"),
    "limitations": ("limitations", "discussion", "conclusion", "future_work"),
}

FALLBACK_FIELDS = {"problem", "method", "architecture"}


class ExtractiveProvider(LLMProvider):
    """Deterministic extractive provider for offline demo and tests.

    It selects verbatim sentences from supplied passages. It is not a
    generative model, but it follows the same JSON contract as the LLM
    provider so the evidence verifier and services can be tested end to end.
    """

    model_name = "extractive-v1"

    async def generate_json(
        self,
        *,
        system: str,
        user: str,
        task: str,
        temperature: float | None = None,
    ) -> dict[str, Any]:
        try:
            payload = json.loads(user)
        except json.JSONDecodeError as exc:
            raise ExtractionFailedError("Extractive provider received invalid payload") from exc
        passages = payload.get("passages") or []
        if task == "summary":
            return {"fields": self._summary_fields(passages)}
        if task == "methodology":
            return {"fields": self._named_fields(passages, METHODOLOGY_FIELDS)}
        if task == "results":
            return {"fields": self._named_fields(passages, RESULTS_FIELDS)}
        if task == "future_scope":
            return {
                "items": self._future_scope(
                    passages,
                    include_limitations=bool(payload.get("include_limitations", True)),
                )
            }
        if task == "project_analysis":
            return self._project_analysis(payload)
        if task == "suggest_improvements":
            return {"suggestions": self._suggestions(payload)}
        if task == "explain_equation":
            return self._equation(passages, payload.get("equation") or "")
        if task == "ask":
            return self._answer(passages, payload.get("question") or "")
        raise ExtractionFailedError(f"Unsupported extractive task: {task}")

    async def judge_support(
        self,
        *,
        items: list[dict[str, Any]],
        temperature: float | None = None,
    ) -> dict[str, Any]:
        """Deterministic support check for the offline provider.

        The real providers use the support prompt. This provider copies the
        selected sentence verbatim, so a normalised substring check is enough
        to keep offline tests and demos stable.
        """
        results: list[dict[str, Any]] = []
        for item in items:
            value = re.sub(r"\s+", " ", str(item.get("value") or "")).strip().lower()
            excerpts = [
                re.sub(r"\s+", " ", str(excerpt or "")).strip().lower()
                for excerpt in item.get("excerpts") or []
            ]
            supported = bool(value) and any(
                value in excerpt or excerpt in value for excerpt in excerpts if excerpt
            )
            results.append(
                {
                    "id": item.get("id"),
                    "supported": supported,
                    "reason": "deterministic substring match",
                }
            )
        return {"results": results}

    def _sentences(self, passages: list[dict[str, Any]]) -> list[Sentence]:
        sentences: list[Sentence] = []
        for passage in passages:
            chunk_id = str(passage.get("chunk_id") or "")
            section = str(passage.get("section") or "other")
            text = str(passage.get("text") or "")
            for piece in SENTENCE_SPLIT_RE.split(text):
                piece = re.sub(r"\s+", " ", piece).strip()
                if len(piece) < 30 or INSTRUCTION_RE.search(piece):
                    continue
                sentences.append(
                    Sentence(text=piece, chunk_id=chunk_id, section=section, index=len(sentences))
                )
        return sentences

    def _matches(self, lower: str, keyword: str) -> bool:
        # Short tokens such as map, iou, wer and f1 must match whole words;
        # otherwise "map" matches "maps" and "wer" matches "answering".
        suffix = r"\b" if len(keyword) <= 4 else ""
        return re.search(rf"\b{re.escape(keyword)}{suffix}", lower) is not None

    def _score(self, sentence: Sentence, field: str) -> float:
        lower = sentence.text.lower()
        score = 0.0
        for keyword in FIELD_KEYWORDS.get(field, ()):
            if self._matches(lower, keyword):
                score += 2.0
        if sentence.section in PREFERRED_SECTIONS.get(field, ()):
            score += 1.0
        if field in {"result", "results", "metric", "metrics"} and re.search(r"\d", sentence.text):
            score += 1.0
        if field in {"result", "results"} and any(
            self._matches(lower, keyword)
            for keyword in ("achiev", "outperform", "improve", "state-of-the-art")
        ):
            score += 2.0
        # Prefer prose over table and figure captions when both are available.
        if CAPTION_RE.match(sentence.text):
            score -= 2.0
        return score

    def _select(
        self, sentences: list[Sentence], field: str, used: set[int] | None = None
    ) -> Sentence | None:
        used = used or set()
        ranked = sorted(
            (item for item in sentences if item.index not in used),
            key=lambda item: (-self._score(item, field), item.index),
        )
        if ranked and self._score(ranked[0], field) > 0:
            return ranked[0]
        if field in FALLBACK_FIELDS:
            for item in ranked:
                if item.section in PREFERRED_SECTIONS.get(field, ()):
                    return item
        return None

    def _evidence(self, sentence: Sentence) -> list[dict[str, Any]]:
        excerpt = sentence.text
        if len(excerpt) > 400:
            excerpt = excerpt[:400].rsplit(" ", 1)[0] or excerpt[:400]
        return [{"chunk_id": sentence.chunk_id, "excerpt": excerpt, "confidence": "high"}]

    def _found(self, name: str, sentence: Sentence | None) -> dict[str, Any]:
        if sentence is None:
            return {"name": name, "status": "not_reported", "value": None, "evidence": []}
        return {
            "name": name,
            "status": "found",
            "value": sentence.text,
            "evidence": self._evidence(sentence),
        }

    def _summary_fields(self, passages: list[dict[str, Any]]) -> list[dict[str, Any]]:
        sentences = self._sentences(passages)
        used: set[int] = set()
        fields: list[dict[str, Any]] = []
        for name in SUMMARY_FIELDS:
            chosen = self._select(sentences, name, used)
            if chosen is not None:
                used.add(chosen.index)
            fields.append(self._found(name, chosen))
        return fields

    def _named_fields(
        self, passages: list[dict[str, Any]], names: tuple[str, ...]
    ) -> list[dict[str, Any]]:
        sentences = self._sentences(passages)
        used: set[int] = set()
        fields: list[dict[str, Any]] = []
        for name in names:
            chosen = self._select(sentences, name, used)
            if chosen is not None:
                used.add(chosen.index)
            fields.append(self._found(name, chosen))
        return fields

    def _future_scope(
        self,
        passages: list[dict[str, Any]],
        *,
        include_limitations: bool,
    ) -> list[dict[str, Any]]:
        explicit_re = re.compile(
            r"\b(future work|future research|future direction|next step|we plan|"
            r"we will|we hope|could be extended|leave .{0,40}future)\b",
            re.IGNORECASE,
        )
        limitation_re = re.compile(
            r"\b(limitation|limited|caveat|constraint|drawback|however|fail|"
            r"not able|difficulty|challenge)\b",
            re.IGNORECASE,
        )
        items: list[dict[str, Any]] = []
        seen: set[str] = set()
        for sentence in self._sentences(passages):
            text = sentence.text
            key = text.casefold()
            if key in seen:
                continue
            if explicit_re.search(text):
                item_type = "explicit_future_work"
                confidence = "high"
            elif include_limitations and limitation_re.search(text):
                item_type = "limitation"
                confidence = "medium"
            else:
                continue
            seen.add(key)
            items.append(
                {
                    "text": text,
                    "type": item_type,
                    "confidence": confidence,
                    "evidence": self._evidence(sentence),
                }
            )
            if len(items) >= 5:
                break
        return items

    def _project_analysis(self, payload: dict[str, Any]) -> dict[str, Any]:
        parts = [str(payload.get("summary") or "")]
        for item in payload.get("files") or []:
            if isinstance(item, dict):
                parts.append(str(item.get("content") or ""))
        text = "\n".join(parts)
        lower = text.lower()
        stack_keywords = (
            ("PyTorch", "pytorch"),
            ("TensorFlow", "tensorflow"),
            ("scikit-learn", "scikit-learn"),
            ("NumPy", "numpy"),
            ("pandas", "pandas"),
            ("Python", "python"),
            ("FastAPI", "fastapi"),
            ("React", "react"),
        )
        method_keywords = (
            ("ResNet", "resnet"),
            ("CNN", "cnn"),
            ("Transformer", "transformer"),
            ("BERT", "bert"),
            ("SVM", "svm"),
            ("random forest", "random forest"),
        )
        stack = [name for name, keyword in stack_keywords if keyword in lower]
        methods = [name for name, keyword in method_keywords if keyword in lower]
        if "image classification" in lower:
            task_type = "image classification"
        elif "segmentation" in lower:
            task_type = "segmentation"
        elif "object detection" in lower:
            task_type = "object detection"
        elif "text classification" in lower:
            task_type = "text classification"
        else:
            task_type = "unknown"
        gaps: list[str] = []
        for line in text.splitlines():
            cleaned = line.strip(" -\t")
            if not cleaned:
                continue
            if any(
                marker in cleaned.lower()
                for marker in ("gap", "missing", "lack", "not implemented", "limitation")
            ):
                if cleaned not in gaps:
                    gaps.append(cleaned)
            if len(gaps) >= 5:
                break
        return {
            "stack": stack,
            "task_type": task_type,
            "existing_methods": methods,
            "apparent_gaps": gaps,
        }

    def _suggestions(self, payload: dict[str, Any]) -> list[dict[str, Any]]:
        project = payload.get("project") or {}
        facts: list[str] = []
        for key in ("apparent_gaps", "existing_methods", "stack"):
            values = project.get(key) or []
            if isinstance(values, str):
                values = [values]
            facts.extend(str(value).strip() for value in values if str(value).strip())
        task_type = str(project.get("task_type") or "").strip()
        if task_type and task_type.lower() != "unknown":
            facts.append(task_type)
        summary = str(project.get("summary") or "").strip()
        if summary:
            facts.append(summary)
        fact = next((value for value in facts if value), "")
        items = payload.get("future_scope") or []
        max_items = int(payload.get("max_items") or 5)
        suggestions: list[dict[str, Any]] = []
        if not fact:
            return suggestions
        for item in items:
            if not isinstance(item, dict):
                continue
            text = str(item.get("text") or "").strip()
            if not text:
                continue
            suggestions.append(
                {
                    "future_scope_id": item.get("id"),
                    "suggestion": f"Apply the paper's stated direction: {text}",
                    "project_fact": fact,
                    "benefit": "Turns a paper-stated direction into a concrete project change.",
                    "effort": "medium",
                }
            )
            if len(suggestions) >= max_items:
                break
        return suggestions

    def _equation(self, passages: list[dict[str, Any]], equation: str) -> dict[str, Any]:
        sentences = self._sentences(passages)
        if not sentences:
            return {"status": "not_reported", "explanation": None, "symbols": [], "evidence": []}
        wanted = re.sub(r"\s+", " ", equation).strip().casefold()
        chosen = next(
            (sentence for sentence in sentences if wanted and wanted in sentence.text.casefold()),
            None,
        )
        if chosen is None:
            chosen = next(
                (
                    sentence
                    for sentence in sentences
                    if "=" in sentence.text or "equation" in sentence.text.casefold()
                ),
                None,
            )
        if chosen is None:
            return {"status": "not_reported", "explanation": None, "symbols": [], "evidence": []}
        return {
            "status": "found",
            "explanation": chosen.text,
            "symbols": [],
            "evidence": self._evidence(chosen),
        }

    def _answer(self, passages: list[dict[str, Any]], question: str) -> dict[str, Any]:
        sentences = self._sentences(passages)
        question_tokens = {
            token
            for token in TOKEN_RE.findall(question.lower())
            if token not in STOPWORDS and len(token) > 1
        }
        if not question_tokens or not sentences:
            return {"status": "not_reported", "value": None, "evidence": []}
        scored: list[tuple[int, Sentence]] = []
        for sentence in sentences:
            tokens = set(TOKEN_RE.findall(sentence.text.lower()))
            overlap = len(tokens & question_tokens)
            if overlap:
                scored.append((overlap, sentence))
        if not scored:
            return {"status": "not_reported", "value": None, "evidence": []}
        scored.sort(key=lambda item: (-item[0], item[1].index))
        best = scored[0][1]
        return {
            "status": "found",
            "value": best.text,
            "evidence": self._evidence(best),
        }
