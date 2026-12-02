from __future__ import annotations

import re

SECTION_TAXONOMY = (
    "abstract",
    "introduction",
    "related_work",
    "method",
    "experiments",
    "results",
    "discussion",
    "limitations",
    "conclusion",
    "future_work",
    "references",
    "appendix",
    "other",
)

RETRIEVABLE_SECTIONS = tuple(section for section in SECTION_TAXONOMY if section != "references")

_HEADING_RULES: list[tuple[str, tuple[str, ...]]] = [
    ("future_work", ("future work", "future research", "future direction", "future scope")),
    ("limitations", ("limitation", "limitations", "threats to validity")),
    ("related_work", ("related work", "related works", "literature review", "prior work")),
    ("references", ("references", "bibliography", "works cited")),
    ("appendix", ("appendix", "appendices", "supplementary material", "supplementary")),
    ("abstract", ("abstract",)),
    ("introduction", ("introduction", "background")),
    ("conclusion", ("conclusion", "conclusions", "concluding remarks")),
    ("discussion", ("discussion",)),
    ("results", ("results", "analysis", "ablation", "findings")),
    ("experiments", ("experiment", "experiments", "experimental", "evaluation", "setup")),
    (
        "method",
        (
            "method",
            "methods",
            "methodology",
            "approach",
            "proposed",
            "architecture",
            "model",
            "implementation",
        ),
    ),
]


def _normalise_heading(text: str) -> str:
    value = text.strip().lower()
    value = re.sub(r"^\d+(?:\.\d+)*[.)]?\s*", "", value)
    value = re.sub(r"^[ivxlcdm]+[.)]\s*", "", value)
    value = re.sub(r"[^a-z0-9 ]+", " ", value)
    return re.sub(r"\s+", " ", value).strip()


def _matches_phrase(normalised: str, phrase: str) -> bool:
    # Word boundaries stop "abstractive" matching "abstract"; the optional
    # plural keeps headings such as "Limitations" and "Methods" working.
    pattern = rf"\b{re.escape(phrase)}(?:s|es)?\b"
    return re.search(pattern, normalised) is not None


def map_section_name(heading: str) -> str | None:
    normalised = _normalise_heading(heading)
    if not normalised:
        return None
    for section, phrases in _HEADING_RULES:
        if any(_matches_phrase(normalised, phrase) for phrase in phrases):
            return section
    return None


def is_retrievable(section_name: str) -> bool:
    return section_name in RETRIEVABLE_SECTIONS
