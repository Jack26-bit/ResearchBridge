from __future__ import annotations

import re
from collections import Counter
from dataclasses import dataclass, field

import fitz

from app.errors import ExtractionFailedError
from app.processing.sections import map_section_name

# Captions are prose-like and often use the body font, so their label is the
# reliable signal. Requiring punctuation after the number avoids treating body
# references such as "Table 2 summarizes ..." as captions.
_CAPTION_RE = re.compile(
    r"^(?:figure|fig\.?|table)\s+[A-Z]?\d+(?:\.\d+)?\s*[:.\-\u2013\u2014]\s+\S",
    re.IGNORECASE,
)


def _is_caption(text: str) -> bool:
    return bool(_CAPTION_RE.match(text.strip()))


@dataclass
class PageSegment:
    page: int | None
    text: str


@dataclass
class ExtractedSection:
    name: str
    ordinal: int
    text: str
    page_start: int | None
    page_end: int | None
    segments: list[PageSegment] = field(default_factory=list)


@dataclass
class ExtractedDocument:
    title: str | None
    authors: list[dict[str, str]]
    sections: list[ExtractedSection]
    page_count: int


@dataclass
class _Block:
    text: str
    page: int
    font_size: float
    bold: bool


def sanitize_text(text: str) -> str:
    """Drop characters PostgreSQL text cannot store, such as NUL bytes.

    PDFs occasionally contain C0 control characters; keeping them would make
    section and chunk inserts fail with an invalid UTF-8 byte error.
    """
    cleaned = text.replace("\u00ad", "")
    cleaned = re.sub(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]", "", cleaned)
    return cleaned


def _clean(text: str) -> str:
    return re.sub(r"[ \t]+", " ", sanitize_text(text)).strip()


def _block_text(block: dict) -> str:
    lines: list[str] = []
    for line in block.get("lines", []):
        spans = line.get("spans", [])
        line_text = "".join(span.get("text", "") for span in spans).strip()
        if line_text:
            lines.append(line_text)
    return _clean(" ".join(lines))


def _block_font(block: dict) -> tuple[float, bool]:
    sizes: list[float] = []
    bold = False
    for line in block.get("lines", []):
        for span in line.get("spans", []):
            if span.get("text", "").strip():
                sizes.append(float(span.get("size", 0)))
                if int(span.get("flags", 0)) & 16:
                    bold = True
    return (max(sizes) if sizes else 0.0, bold)


def _body_font_size(blocks: list[_Block]) -> float:
    weighted: Counter[float] = Counter()
    for block in blocks:
        weighted[round(block.font_size * 2) / 2] += len(block.text)
    return weighted.most_common(1)[0][0] if weighted else 10.0


def _looks_like_heading(block: _Block, body_size: float) -> bool:
    text = block.text
    if not text or len(text) > 140:
        return False
    mapped = map_section_name(text)
    numbered = bool(re.match(r"^\d+(\.\d+)*\s+\S", text)) and len(text) < 90
    larger = block.font_size >= body_size * 1.15 and len(text) < 110
    if not (numbered or larger or block.bold):
        # A known heading in body font is accepted only when it is short and
        # is not a full sentence (e.g. "Abstract" or "Related Work").
        return bool(mapped and len(text.split()) <= 5 and not text.endswith((".", ";", ",")))
    if text.endswith((".", ";", ",")) and not mapped:
        return False
    return True


def _parse_metadata_title(metadata: dict) -> str | None:
    title = _clean(metadata.get("title") or "")
    if not title or len(title) < 4:
        return None
    if title.lower().startswith(("microsoft word", "untitled")):
        return None
    return title


def _parse_metadata_authors(metadata: dict) -> list[dict[str, str]]:
    raw = _clean(metadata.get("author") or "")
    if not raw:
        return []
    parts = re.split(r"[;,]\s*|\s+and\s+", raw)
    return [{"name": part} for part in parts if part and len(part) < 120]


def extract_pdf(content: bytes) -> ExtractedDocument:
    try:
        document = fitz.open(stream=content, filetype="pdf")
    except Exception as exc:  # PyMuPDF raises several exception types
        raise ExtractionFailedError(f"Could not open PDF: {exc}") from exc

    try:
        if document.page_count == 0:
            raise ExtractionFailedError("PDF has no pages")
        all_blocks: list[_Block] = []
        page_blocks: dict[int, list[_Block]] = {}
        for page_index in range(document.page_count):
            page = document.load_page(page_index)
            raw = page.get_text("dict", sort=True)
            blocks: list[_Block] = []
            for block in raw.get("blocks", []):
                if block.get("type") != 0:
                    continue
                text = _block_text(block)
                if not text:
                    continue
                font_size, bold = _block_font(block)
                item = _Block(
                    text=text,
                    page=page_index + 1,
                    font_size=font_size,
                    bold=bold,
                )
                blocks.append(item)
                all_blocks.append(item)
            page_blocks[page_index + 1] = blocks

        if not any(block.text for block in all_blocks):
            raise ExtractionFailedError("PDF contains no extractable text")

        body_size = _body_font_size(all_blocks)
        sections: list[ExtractedSection] = []
        current_name = "other"
        current_segments: list[PageSegment] = []
        current_ordinal = 1

        def flush() -> None:
            nonlocal current_segments, current_ordinal
            text = "\n\n".join(segment.text for segment in current_segments if segment.text).strip()
            if not text:
                current_segments = []
                return
            page_numbers = [segment.page for segment in current_segments if segment.text]
            sections.append(
                ExtractedSection(
                    name=current_name,
                    ordinal=current_ordinal,
                    text=text,
                    page_start=min(page_numbers) if page_numbers else None,
                    page_end=max(page_numbers) if page_numbers else None,
                    segments=[seg for seg in current_segments if seg.text],
                )
            )
            current_ordinal += 1
            current_segments = []

        for page_number in range(1, document.page_count + 1):
            for block in page_blocks.get(page_number, []):
                if _is_caption(block.text):
                    # Captions describe figures and tables; keeping them in the
                    # current section makes retrieval quote table labels as if
                    # they were findings. They are not part of the body prose.
                    continue
                if _looks_like_heading(block, body_size):
                    mapped = map_section_name(block.text)
                    flush()
                    current_name = mapped or "other"
                    current_segments = [PageSegment(page=page_number, text=block.text)]
                    continue
                if current_segments and current_segments[-1].page == page_number:
                    current_segments[-1].text += "\n\n" + block.text
                else:
                    current_segments.append(PageSegment(page=page_number, text=block.text))
        flush()

        if not sections:
            raise ExtractionFailedError("No sections could be extracted from PDF")

        metadata = document.metadata or {}
        return ExtractedDocument(
            title=_parse_metadata_title(metadata),
            authors=_parse_metadata_authors(metadata),
            sections=sections,
            page_count=document.page_count,
        )
    finally:
        document.close()
