from __future__ import annotations

import re
from dataclasses import dataclass

from app.config import Settings, get_settings
from app.processing.pdf import ExtractedSection, PageSegment
from app.processing.sections import is_retrievable


@dataclass
class ChunkDraft:
    section_name: str
    section_ordinal: int
    page_start: int | None
    page_end: int | None
    text: str


def _boundary(text: str, start: int, proposed_end: int, minimum: int) -> int:
    if proposed_end >= len(text):
        return len(text)
    search_start = max(start + minimum, start + 1)
    window = text[search_start:proposed_end]
    for marker in ("\n\n", ". ", "; ", " "):
        position = window.rfind(marker)
        if position >= 0:
            return search_start + position + len(marker)
    return proposed_end


def chunk_sections(
    sections: list[ExtractedSection],
    *,
    settings: Settings | None = None,
    chunk_size: int | None = None,
    overlap: int | None = None,
) -> list[ChunkDraft]:
    cfg = settings or get_settings()
    size = chunk_size or cfg.chunk_size
    overlap_chars = overlap if overlap is not None else cfg.chunk_overlap
    if size <= 0:
        raise ValueError("chunk_size must be positive")
    if overlap_chars < 0 or overlap_chars >= size:
        raise ValueError("overlap must be between 0 and chunk_size")

    chunks: list[ChunkDraft] = []
    for section in sections:
        if not is_retrievable(section.name) or not section.text.strip():
            continue
        text_parts: list[str] = []
        page_map: list[int | None] = []
        for index, segment in enumerate(section.segments):
            if index:
                text_parts.append("\n\n")
                page_map.extend([segment.page] * 2)
            text_parts.append(segment.text)
            page_map.extend([segment.page] * len(segment.text))
        text = "".join(text_parts)
        if len(page_map) != len(text):
            page_map = [section.page_start] * len(text)

        start = 0
        while start < len(text):
            proposed_end = min(start + size, len(text))
            end = _boundary(text, start, proposed_end, max(size // 2, 1))
            raw = text[start:end]
            if raw.strip():
                left = len(raw) - len(raw.lstrip())
                right = len(raw.rstrip())
                chunk_start = start + left
                chunk_end = start + right
                pages = [page for page in page_map[chunk_start:chunk_end] if page is not None]
                chunks.append(
                    ChunkDraft(
                        section_name=section.name,
                        section_ordinal=section.ordinal,
                        page_start=min(pages) if pages else section.page_start,
                        page_end=max(pages) if pages else section.page_end,
                        text=raw.strip(),
                    )
                )
            if end >= len(text):
                break
            next_start = end - overlap_chars
            if next_start <= start:
                next_start = end
            start = next_start

    return chunks


def chunk_text(text: str, *, size: int = 1200, overlap: int = 200) -> list[str]:
    """Utility used by tests and callers that only have a plain abstract."""
    normalised = re.sub(r"\s+", " ", text).strip()
    fake_section = ExtractedSection(
        name="abstract",
        ordinal=1,
        text=normalised,
        page_start=None,
        page_end=None,
        segments=[PageSegment(page=None, text=normalised)],
    )
    drafts = chunk_sections([fake_section], chunk_size=size, overlap=overlap)
    return [draft.text for draft in drafts]
