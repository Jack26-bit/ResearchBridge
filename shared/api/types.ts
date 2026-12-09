export type EnvelopeStatus = "ok" | "partial" | "error";
export type FieldStatus = "found" | "not_reported";
export type Provenance = "published" | "ai_suggested";
export type Confidence = "high" | "medium" | "low";
export type FutureScopeType = "explicit_future_work" | "limitation" | "open_problem";
export type CitationDirection = "references" | "citing" | "both";
export type SummaryMode = "skim" | "understand" | "reproduce";

export interface ErrorDetail {
  code: string;
  message: string;
}

export interface WarningMessage {
  code: string;
  message: string;
}

export interface SourceRef {
  paper_id: string;
  title: string;
  url?: string | null;
}

export interface Envelope<T> {
  status: EnvelopeStatus;
  data: T | null;
  sources: SourceRef[];
  warnings: WarningMessage[];
  error: ErrorDetail | null;
}

export interface ApiResponse<T> {
  envelope: Envelope<T>;
  httpStatus: number;
}

export interface Evidence {
  paper_id: string;
  chunk_id: string;
  section: string;
  page?: number | null;
  excerpt: string;
  provenance: Provenance;
  confidence: Confidence;
}

export interface ExtractedField {
  name?: string | null;
  status: FieldStatus;
  value?: unknown;
  evidence: Evidence[];
}

export interface SummaryData {
  paper_id: string;
  mode: SummaryMode;
  fields: ExtractedField[];
}

export interface MethodologyData {
  paper_id: string;
  fields: ExtractedField[];
}

export interface ResultsData {
  paper_id: string;
  fields: ExtractedField[];
}

export interface FutureScopeItem {
  text: string;
  type: FutureScopeType;
  evidence: Evidence[];
  confidence: Confidence;
  provenance: "published";
}

export interface FutureScopeData {
  paper_id: string;
  include_limitations: boolean;
  items: FutureScopeItem[];
}

export interface AnswerData {
  paper_id: string;
  question: string;
  status: FieldStatus;
  value?: string | null;
  evidence: Evidence[];
  provenance: Provenance;
}

export interface CitationItem {
  title: string;
  authors: string[];
  year?: number | null;
  venue?: string | null;
  doi?: string | null;
  arxiv_id?: string | null;
  url?: string | null;
  source: string;
  relationship: "reference" | "citing";
  provenance: "published";
}

export interface CitationsData {
  paper_id: string;
  direction: CitationDirection;
  references: CitationItem[];
  citing: CitationItem[];
}

export interface ImplementationRepo {
  name: string;
  url: string;
  owner?: string | null;
  framework?: string | null;
  stars?: number | null;
  license?: string | null;
  linked_from: string;
  source: string;
  provenance: "published";
}

export interface ImplementationsData {
  paper_id: string;
  repositories: ImplementationRepo[];
}

export interface EquationSymbol {
  symbol: string;
  meaning: string;
  defined_in_paper: boolean;
  evidence: Evidence[];
}

export interface EquationExplanationData {
  paper_id: string;
  equation: string;
  status: FieldStatus;
  explanation?: string | null;
  symbols: EquationSymbol[];
  evidence: Evidence[];
  provenance: "ai_suggested";
}

export interface ResearchGap {
  text: string;
  type: FutureScopeType;
  paper_id: string;
  paper_title: string;
  evidence: Evidence[];
  confidence: Confidence;
  provenance: "published";
}

export interface ResearchGapsData {
  topic?: string | null;
  paper_ids: string[];
  gaps: ResearchGap[];
}

export interface CompareCell {
  status: FieldStatus;
  value?: string | null;
  evidence: Evidence[];
}

export interface CompareMatrix {
  papers: string[];
  aspects: string[];
  cells: Record<string, Record<string, CompareCell>>;
  summary: string;
  summary_provenance: Provenance;
  summary_evidence: Evidence[];
  pending?: Array<Record<string, string | number>>;
}

export interface Author {
  name?: string;
  [key: string]: unknown;
}

export interface PaperOut {
  id: string;
  doi?: string | null;
  arxiv_id?: string | null;
  title: string;
  authors: Author[];
  year?: number | null;
  venue?: string | null;
  abstract?: string | null;
  source: string;
  license?: string | null;
  access_status: string;
  url?: string | null;
  pdf_url?: string | null;
}

export interface SearchResult {
  paper_id: string;
  title: string;
  authors: string[];
  year?: number | null;
  venue?: string | null;
  abstract_snippet?: string | null;
  link?: string | null;
  source: string;
  doi?: string | null;
  arxiv_id?: string | null;
}

export interface SearchData {
  query: string;
  results: SearchResult[];
}

export interface SectionOut {
  id: string;
  name: string;
  ordinal: number;
  page_start?: number | null;
  page_end?: number | null;
  text: string;
}

export interface JobOut {
  id: string;
  paper_id?: string | null;
  status: string;
  error?: string | null;
  created_at: string;
}

export interface LibraryItemOut {
  paper: PaperOut;
  saved_from?: string | null;
  notes?: string | null;
  saved_at: string;
}

export interface LibraryData {
  items: LibraryItemOut[];
}

export interface IngestPendingData {
  paper_id: string;
  job_id: string;
  retry_after_seconds: number;
  retry_hint?: string;
}

export interface UploadData extends IngestPendingData {
  paper: PaperOut;
}

export interface ProjectFileRead {
  path: string;
  bytes: number;
  reason: string;
}

export interface ProjectFileSkipped {
  path: string;
  reason: string;
}

export interface ProjectAnalysis {
  summary: string;
  stack: string[];
  task_type: string;
  existing_methods: string[];
  apparent_gaps: string[];
  files_read: ProjectFileRead[];
  files_skipped: ProjectFileSkipped[];
  read_policy: string;
  provenance: "ai_suggested";
}

export interface ImprovementSuggestion {
  suggestion: string;
  authors_statement: string;
  future_scope: FutureScopeItem;
  project_fact: string;
  benefit: string;
  effort: "small" | "medium" | "large";
  related_papers: SourceRef[];
  provenance: "ai_suggested";
}

export interface SuggestionsData {
  project_summary: string;
  suggestions: ImprovementSuggestion[];
}
