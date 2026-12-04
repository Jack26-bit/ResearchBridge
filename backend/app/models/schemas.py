from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, Field, model_validator

EnvelopeStatus = Literal["ok", "partial", "error"]
FieldStatus = Literal["found", "not_reported"]
Provenance = Literal["published", "ai_suggested"]
Confidence = Literal["high", "medium", "low"]
FutureScopeType = Literal["explicit_future_work", "limitation", "open_problem"]
CitationDirection = Literal["references", "citing", "both"]


class ErrorDetail(BaseModel):
    code: str
    message: str


class SourceRef(BaseModel):
    paper_id: str
    title: str
    url: str | None = None


class WarningMessage(BaseModel):
    code: str
    message: str


class Envelope(BaseModel):
    status: EnvelopeStatus
    data: Any | None = None
    sources: list[SourceRef] = Field(default_factory=list)
    warnings: list[WarningMessage] = Field(default_factory=list)
    error: ErrorDetail | None = None

    @model_validator(mode="after")
    def error_matches_status(self) -> Envelope:
        if self.status == "error" and self.error is None:
            raise ValueError("status=error requires an error object")
        if self.status != "error" and self.error is not None:
            raise ValueError("error must be null unless status=error")
        return self


class Evidence(BaseModel):
    paper_id: str
    chunk_id: str
    section: str
    page: int | None = None
    excerpt: str
    provenance: Provenance
    confidence: Confidence


class ExtractedField(BaseModel):
    name: str | None = None
    status: FieldStatus
    value: Any | None = None
    evidence: list[Evidence] = Field(default_factory=list)

    @model_validator(mode="after")
    def valid_shape(self) -> ExtractedField:
        if self.status == "found":
            if self.value is None or self.value == "" or not self.evidence:
                raise ValueError("found fields require a value and evidence")
        else:
            if self.value is not None or self.evidence:
                raise ValueError("not_reported fields require value=null and no evidence")
        return self


class SummaryData(BaseModel):
    paper_id: str
    mode: Literal["skim", "understand", "reproduce"]
    fields: list[ExtractedField]


class MethodologyData(BaseModel):
    paper_id: str
    fields: list[ExtractedField]


class ResultsData(BaseModel):
    paper_id: str
    fields: list[ExtractedField]


class FutureScopeItem(BaseModel):
    text: str = Field(min_length=1)
    type: FutureScopeType
    evidence: list[Evidence] = Field(min_length=1)
    confidence: Confidence
    provenance: Literal["published"] = "published"


class FutureScopeData(BaseModel):
    paper_id: str
    include_limitations: bool = True
    items: list[FutureScopeItem]


class ProjectFileRead(BaseModel):
    path: str
    bytes: int
    reason: str = "explicitly listed by the user"


class ProjectFileSkipped(BaseModel):
    path: str
    reason: str


class ProjectAnalysis(BaseModel):
    summary: str
    stack: list[str] = Field(default_factory=list)
    task_type: str = "unknown"
    existing_methods: list[str] = Field(default_factory=list)
    apparent_gaps: list[str] = Field(default_factory=list)
    files_read: list[ProjectFileRead] = Field(default_factory=list)
    files_skipped: list[ProjectFileSkipped] = Field(default_factory=list)
    read_policy: str = (
        "Reads only the project summary and the text files explicitly listed by the user. "
        "Never reads .env files, key files, credentials or secret-like paths."
    )
    provenance: Literal["ai_suggested"] = "ai_suggested"


class ProjectAnalyseRequest(BaseModel):
    summary: str = Field(min_length=1, max_length=20000)
    files: list[str] | None = Field(default=None, max_length=50)


class ImprovementSuggestion(BaseModel):
    suggestion: str
    authors_statement: str
    future_scope: FutureScopeItem
    project_fact: str
    benefit: str
    effort: Literal["small", "medium", "large"]
    related_papers: list[SourceRef] = Field(default_factory=list)
    provenance: Literal["ai_suggested"] = "ai_suggested"


class SuggestionsData(BaseModel):
    project_summary: str
    suggestions: list[ImprovementSuggestion]


class SuggestImprovementsRequest(BaseModel):
    project_context: ProjectAnalysis
    paper_ids: list[str] = Field(min_length=1, max_length=10)
    max_items: int = Field(default=5, ge=1, le=10)


class CitationItem(BaseModel):
    title: str
    authors: list[str] = Field(default_factory=list)
    year: int | None = None
    venue: str | None = None
    doi: str | None = None
    arxiv_id: str | None = None
    url: str | None = None
    source: str
    relationship: Literal["reference", "citing"]
    provenance: Literal["published"] = "published"


class CitationsData(BaseModel):
    paper_id: str
    direction: CitationDirection
    references: list[CitationItem] = Field(default_factory=list)
    citing: list[CitationItem] = Field(default_factory=list)


class ImplementationRepo(BaseModel):
    name: str
    url: str
    owner: str | None = None
    framework: str | None = None
    stars: int | None = None
    license: str | None = None
    linked_from: str
    source: str
    provenance: Literal["published"] = "published"


class ImplementationsData(BaseModel):
    paper_id: str
    repositories: list[ImplementationRepo] = Field(default_factory=list)


class EquationRequest(BaseModel):
    equation: str = Field(min_length=1, max_length=2000)


class EquationSymbol(BaseModel):
    symbol: str = Field(min_length=1)
    meaning: str = Field(min_length=1)
    defined_in_paper: bool = True
    evidence: list[Evidence] = Field(default_factory=list)


class EquationExplanation(BaseModel):
    paper_id: str
    equation: str
    status: FieldStatus
    explanation: str | None = None
    symbols: list[EquationSymbol] = Field(default_factory=list)
    evidence: list[Evidence] = Field(default_factory=list)
    provenance: Literal["ai_suggested"] = "ai_suggested"


class ResearchGap(BaseModel):
    text: str = Field(min_length=1)
    type: FutureScopeType
    paper_id: str
    paper_title: str
    evidence: list[Evidence] = Field(min_length=1)
    confidence: Confidence
    provenance: Literal["published"] = "published"


class ResearchGapsData(BaseModel):
    topic: str | None = None
    paper_ids: list[str] = Field(default_factory=list)
    gaps: list[ResearchGap] = Field(default_factory=list)


class ResearchGapsRequest(BaseModel):
    paper_ids: list[str] | None = Field(default=None, max_length=10)
    topic: str | None = Field(default=None, min_length=1, max_length=500)
    max_items: int = Field(default=10, ge=1, le=20)

    @model_validator(mode="after")
    def source_required(self) -> ResearchGapsRequest:
        if not self.paper_ids and not (self.topic and self.topic.strip()):
            raise ValueError("paper_ids or topic is required")
        return self


class AnswerData(BaseModel):
    paper_id: str
    question: str
    status: FieldStatus
    value: str | None = None
    evidence: list[Evidence] = Field(default_factory=list)
    provenance: Provenance = "ai_suggested"


class CompareCell(BaseModel):
    status: FieldStatus
    value: str | None = None
    evidence: list[Evidence] = Field(default_factory=list)


class CompareMatrix(BaseModel):
    papers: list[str]
    aspects: list[str]
    cells: dict[str, dict[str, CompareCell]]
    summary: str
    summary_provenance: Provenance = "ai_suggested"
    summary_evidence: list[Evidence] = Field(default_factory=list)


class PaperOut(BaseModel):
    id: str
    doi: str | None = None
    arxiv_id: str | None = None
    title: str
    authors: list[dict[str, Any]]
    year: int | None = None
    venue: str | None = None
    abstract: str | None = None
    source: str
    license: str | None = None
    access_status: str
    url: str | None = None
    pdf_url: str | None = None
    owner_id: str | None = None


class SearchResult(BaseModel):
    paper_id: str
    title: str
    authors: list[str]
    year: int | None = None
    venue: str | None = None
    abstract_snippet: str | None = None
    link: str | None = None
    source: str
    doi: str | None = None
    arxiv_id: str | None = None


class SectionOut(BaseModel):
    id: str
    name: str
    ordinal: int
    page_start: int | None = None
    page_end: int | None = None
    text: str


class JobOut(BaseModel):
    id: str
    paper_id: str | None = None
    status: str
    error: str | None = None
    created_at: str


class LibraryItemOut(BaseModel):
    paper: PaperOut
    saved_from: str | None = None
    notes: str | None = None
    saved_at: str


class AskRequest(BaseModel):
    question: str = Field(min_length=1, max_length=2000)
    sections: list[str] | None = None


class CompareRequest(BaseModel):
    paper_ids: list[str] = Field(min_length=2, max_length=6)
    aspects: list[str] | None = None


class ResolveRequest(BaseModel):
    url: str | None = None
    doi: str | None = None
    arxiv_id: str | None = None


class SaveLibraryRequest(BaseModel):
    paper_id: str
    saved_from: str = "web"
    notes: str | None = None


class SearchData(BaseModel):
    query: str
    results: list[SearchResult]


class IngestPendingData(BaseModel):
    paper_id: str
    job_id: str
    retry_after_seconds: int
    retry_hint: str
