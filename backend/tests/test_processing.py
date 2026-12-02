from __future__ import annotations

import math
import re
from pathlib import Path

import fitz
import pytest

from app.models.db import Chunk
from app.processing.chunking import chunk_sections, chunk_text
from app.processing.embeddings import HashEmbeddingProvider
from app.processing.pdf import ExtractedSection, PageSegment, extract_pdf, sanitize_text
from app.processing.sections import map_section_name


def make_pdf() -> bytes:
    document = fitz.open()
    document.set_metadata({"title": "Bridge Study", "author": "Alice Example, Bob Example"})
    page = document.new_page()
    y = 72
    lines = [
        ("Bridge Study", 20),
        ("Alice Example, Bob Example", 10),
        ("Abstract", 14),
        ("We study spans and retrieval in research systems. This is the abstract.", 10),
        ("1 Introduction", 14),
        ("Research systems need reliable retrieval and evidence. We introduce a bridge.", 10),
    ]
    for text, size in lines:
        page.insert_text((72, y), text, fontsize=size)
        y += 28
    page2 = document.new_page()
    y = 72
    for text, size in [
        ("2 Method", 14),
        ("We propose a two-stage retrieval method with a verifier.", 10),
        ("3 Results", 14),
        ("The method reaches 91.2% citation accuracy on the test set.", 10),
        ("References", 14),
        ("[1] A. Example. A paper. 2020.", 10),
    ]:
        page2.insert_text((72, y), text, fontsize=size)
        y += 28
    data = document.tobytes()
    document.close()
    return data


def make_caption_pdf() -> bytes:
    document = fitz.open()
    page = document.new_page()
    y = 72
    lines = [
        ("Caption Study", 20),
        ("Abstract", 14),
        ("This paper studies captions in research papers.", 10),
        ("1 Method", 14),
        ("We propose a two-stage retrieval method.", 10),
        ("Figure 1: A diagram of the retrieval method.", 10),
        ("The method uses a verifier after retrieval.", 10),
        ("Table 1: Results on the held-out test set.", 10),
        ("Table 1 shows the main results.", 10),
        ("2 Results", 14),
        ("The method reaches 91.2% accuracy.", 10),
    ]
    for text, size in lines:
        page.insert_text((72, y), text, fontsize=size)
        y += 28
    data = document.tobytes()
    document.close()
    return data


def test_embedding_column_exposes_pgvector_comparator():
    # Retrieval orders by Chunk.embedding.cosine_distance on PostgreSQL.
    assert hasattr(Chunk.embedding, "cosine_distance")


def test_sanitize_text_removes_nul_and_control_bytes():
    assert sanitize_text("a\x00b\x07c") == "abc"
    assert sanitize_text("line one\nline two\tend") == "line one\nline two\tend"
    assert sanitize_text("soft\u00adhyphen") == "softhyphen"


def test_section_taxonomy_mapping():
    assert map_section_name("1 Introduction") == "introduction"
    assert map_section_name("2. Related Work") == "related_work"
    assert map_section_name("3 Method") == "method"
    assert map_section_name("4.1 Experimental Setup") == "experiments"
    assert map_section_name("5 Results and Analysis") == "results"
    assert map_section_name("6 Limitations") == "limitations"
    assert map_section_name("7 Conclusion and Future Work") == "future_work"
    assert map_section_name("References") == "references"
    assert map_section_name("Appendix A") == "appendix"
    assert map_section_name("A Random Heading") is None
    assert map_section_name("3.2 Abstractive Question Answering") is None
    assert map_section_name("Limitations") == "limitations"
    assert map_section_name("Methods") == "method"


def test_extract_pdf_sections_and_pages():
    document = extract_pdf(make_pdf())
    assert document.page_count == 2
    assert document.title == "Bridge Study"
    assert document.authors == [{"name": "Alice Example"}, {"name": "Bob Example"}]
    names = [section.name for section in document.sections]
    assert "abstract" in names
    assert "introduction" in names
    assert "method" in names
    assert "results" in names
    assert "references" in names
    method = next(section for section in document.sections if section.name == "method")
    assert method.page_start == 2
    assert "two-stage" in method.text


def test_chunking_respects_size_overlap_and_pages():
    text = ("This is a sentence about retrieval. " * 80).strip()
    section = ExtractedSection(
        name="method",
        ordinal=1,
        text=text,
        page_start=1,
        page_end=3,
        segments=[
            PageSegment(page=1, text=text[:1000]),
            PageSegment(page=2, text=text[1000:2000]),
            PageSegment(page=3, text=text[2000:]),
        ],
    )
    chunks = chunk_sections([section], chunk_size=700, overlap=100)
    assert len(chunks) >= 2
    assert all(len(chunk.text) <= 700 for chunk in chunks)
    assert chunks[0].page_start == 1
    assert chunks[-1].page_end == 3
    assert all(chunk.section_name == "method" for chunk in chunks)


def test_references_are_not_chunked():
    section = ExtractedSection(
        name="references",
        ordinal=1,
        text="[1] A reference.",
        page_start=2,
        page_end=2,
        segments=[PageSegment(page=2, text="[1] A reference.")],
    )
    assert chunk_sections([section]) == []


def test_abstract_chunk_has_no_page():
    chunks = chunk_text("A short abstract about retrieval.", size=200, overlap=20)
    assert chunks == ["A short abstract about retrieval."]


@pytest.mark.asyncio
async def test_hash_embeddings_are_deterministic_and_normalised():
    provider = HashEmbeddingProvider(384)
    first = await provider.embed_query("retrieval augmented generation")
    second = await provider.embed_query("retrieval augmented generation")
    assert first == second
    assert len(first) == 384
    assert math.isclose(sum(value * value for value in first), 1.0, rel_tol=1e-6)
    assert provider.model_name == "hash-bow-384"


CAPTION_LINE_RE = re.compile(
    r"^(?:figure|fig\.?|table)\s+[A-Z]?\d+(?:\.\d+)?\s*[:.\-\u2013\u2014]\s+\S",
    re.IGNORECASE,
)

DEMO_PDFS = {
    "transformer": (
        Path(__file__).resolve().parents[1]
        / ".data"
        / "pdfs"
        / "e77f26ca-5a82-481c-bf67-18ceaacf9442.pdf"
    ),
    "bert": (
        Path(__file__).resolve().parents[1]
        / ".data"
        / "pdfs"
        / "2e76c398-fd7c-4762-89ca-49b225429fd8.pdf"
    ),
    "rag": (
        Path(__file__).resolve().parents[1]
        / ".data"
        / "pdfs"
        / "1587c145-184f-4a59-a314-5a72b6502f33.pdf"
    ),
}


@pytest.fixture(scope="module")
def demo_documents():
    missing = [str(path) for path in DEMO_PDFS.values() if not path.exists()]
    if missing:
        pytest.skip(f"demo PDFs are not present: {', '.join(missing)}")
    return {label: extract_pdf(path.read_bytes()) for label, path in DEMO_PDFS.items()}


def test_extract_pdf_excludes_figure_and_table_captions():
    document = extract_pdf(make_caption_pdf())
    text = "\n".join(section.text for section in document.sections)

    assert "Figure 1: A diagram of the retrieval method." not in text
    assert "Table 1: Results on the held-out test set." not in text
    assert "Table 1 shows the main results." in text
    assert "The method uses a verifier after retrieval." in text
    assert not any(CAPTION_LINE_RE.match(line) for line in text.splitlines())


def test_demo_papers_exclude_captions_from_body_sections(demo_documents):
    captions = {
        "transformer": (
            "Figure 1: The Transformer - model architecture.",
            "Table 3: Variations on the Transformer architecture.",
        ),
        "bert": (
            "Figure 1: Overall pre-training",
            "Table 5: Ablation over the pre-training tasks",
            "Table 7: CoNLL-2003 Named Entity Recognition",
        ),
        "rag": (
            "Figure 1: Overview of our approach.",
            "Table 4: Human assessments for the Jeopardy Question Generation Task.",
            "Table 5: Ratio of distinct to total tri-grams for generation tasks.",
        ),
    }
    body_references = {
        "transformer": "Table 2 summarizes our results",
        "bert": "Table 2 shows top leaderboard entries",
        "rag": "Table 1 shows results for RAG",
    }

    for label, document in demo_documents.items():
        text = "\n".join(section.text for section in document.sections)
        assert not any(CAPTION_LINE_RE.match(line) for line in text.splitlines()), label
        for caption in captions[label]:
            assert caption not in text, (label, caption)
        assert body_references[label] in text, label
