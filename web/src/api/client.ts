import type {
  AnswerData,
  ApiResponse,
  CitationDirection,
  CitationsData,
  CompareMatrix,
  Envelope,
  EquationExplanationData,
  FutureScopeData,
  ImplementationsData,
  IngestPendingData,
  JobOut,
  LibraryData,
  LibraryItemOut,
  MethodologyData,
  PaperOut,
  ProjectAnalysis,
  ResearchGapsData,
  ResultsData,
  SearchData,
  SectionOut,
  SuggestionsData,
  SummaryData,
  SummaryMode,
  UploadData,
  WarningMessage,
} from "./types";

export type { ApiResponse } from "./types";

const TOKEN_KEY = "researchbridge.token";
const BASE_URL_KEY = "researchbridge.baseUrl";

const ENV_BASE_URL = (import.meta.env.VITE_API_BASE_URL as string | undefined)?.trim();

export const DEFAULT_BASE_URL = (ENV_BASE_URL || "http://localhost:8000").replace(/\/+$/, "");

export interface ApiConfig {
  token: string;
  baseUrl: string;
}

export function getStoredConfig(): ApiConfig {
  try {
    const token = localStorage.getItem(TOKEN_KEY) ?? "";
    const storedBaseUrl = localStorage.getItem(BASE_URL_KEY)?.trim();
    return {
      token,
      baseUrl: (storedBaseUrl || DEFAULT_BASE_URL).replace(/\/+$/, ""),
    };
  } catch {
    return { token: "", baseUrl: DEFAULT_BASE_URL };
  }
}

export function saveConfig(values: { token?: string; baseUrl?: string }): void {
  try {
    if (values.token !== undefined) {
      localStorage.setItem(TOKEN_KEY, values.token);
    }
    if (values.baseUrl !== undefined) {
      localStorage.setItem(BASE_URL_KEY, values.baseUrl.replace(/\/+$/, ""));
    }
  } catch {
    // Storage can be unavailable; the current tab keeps the values in memory.
  }
}

export function clearStoredToken(): void {
  try {
    localStorage.removeItem(TOKEN_KEY);
  } catch {
    // Nothing to clear when storage is unavailable.
  }
}

export class ApiError extends Error {
  readonly code: string;
  readonly httpStatus: number;
  readonly warnings: WarningMessage[];

  constructor(
    message: string,
    options: {
      code?: string;
      httpStatus?: number;
      warnings?: WarningMessage[];
    } = {},
  ) {
    super(message);
    this.name = "ApiError";
    this.code = options.code ?? "REQUEST_FAILED";
    this.httpStatus = options.httpStatus ?? 0;
    this.warnings = options.warnings ?? [];
  }
}

export function asApiError(error: unknown): ApiError {
  if (error instanceof ApiError) {
    return error;
  }
  if (error instanceof Error) {
    return new ApiError(error.message);
  }
  return new ApiError("An unexpected error occurred.");
}

export function isAbortError(error: unknown): boolean {
  return error instanceof Error && error.name === "AbortError";
}

interface RequestOptions {
  method?: "GET" | "POST" | "DELETE";
  body?: unknown;
  formData?: FormData;
  signal?: AbortSignal;
  token?: string;
  baseUrl?: string;
}

type QueryValue = string | number | boolean | null | undefined | string[];

function toQuery(params: Record<string, QueryValue>): string {
  const search = new URLSearchParams();
  for (const [key, value] of Object.entries(params)) {
    if (value === undefined || value === null || value === "") {
      continue;
    }
    if (Array.isArray(value)) {
      for (const item of value) {
        if (item) {
          search.append(key, item);
        }
      }
    } else {
      search.set(key, String(value));
    }
  }
  const text = search.toString();
  return text ? `?${text}` : "";
}

async function request<T>(path: string, options: RequestOptions = {}): Promise<ApiResponse<T>> {
  const stored = getStoredConfig();
  const token = options.token ?? stored.token;
  const baseUrl = (options.baseUrl ?? stored.baseUrl).replace(/\/+$/, "");

  if (!token) {
    throw new ApiError("Add your ResearchBridge API token in Settings to continue.", {
      code: "NO_TOKEN",
    });
  }

  const headers: Record<string, string> = {
    Accept: "application/json",
    Authorization: `Bearer ${token}`,
  };

  let body: BodyInit | undefined;
  if (options.formData) {
    body = options.formData;
  } else if (options.body !== undefined) {
    headers["Content-Type"] = "application/json";
    body = JSON.stringify(options.body);
  }

  let response: Response;
  try {
    response = await fetch(`${baseUrl}${path}`, {
      method: options.method ?? "GET",
      headers,
      body,
      signal: options.signal,
    });
  } catch (error) {
    if (isAbortError(error)) {
      throw error;
    }
    throw new ApiError(
      `Could not reach the API at ${baseUrl}. Is the backend running, and is this origin allowed by CORS_ORIGINS?`,
      { code: "NETWORK_ERROR" },
    );
  }

  let payload: Envelope<T> | null = null;
  try {
    payload = (await response.json()) as Envelope<T>;
  } catch {
    payload = null;
  }

  if (payload === null) {
    throw new ApiError(`The API returned an unreadable response (HTTP ${response.status}).`, {
      code: "BAD_RESPONSE",
      httpStatus: response.status,
    });
  }

  if (payload.status === "error" || !response.ok) {
    throw new ApiError(payload.error?.message ?? `Request failed (HTTP ${response.status}).`, {
      code: payload.error?.code ?? "REQUEST_FAILED",
      httpStatus: response.status,
      warnings: payload.warnings ?? [],
    });
  }

  return { envelope: payload, httpStatus: response.status };
}

export interface SearchParams {
  query: string;
  limit?: number;
  yearFrom?: number;
  sources?: string[];
  signal?: AbortSignal;
}

export function searchPapers(params: SearchParams): Promise<ApiResponse<SearchData>> {
  const query = toQuery({
    query: params.query,
    limit: params.limit,
    year_from: params.yearFrom,
    sources: params.sources,
  });
  return request<SearchData>(`/v1/papers/search${query}`, { signal: params.signal });
}

export function getPaper(paperId: string, signal?: AbortSignal): Promise<ApiResponse<PaperOut>> {
  return request<PaperOut>(`/v1/papers/${encodeURIComponent(paperId)}`, { signal });
}

export function getSections(
  paperId: string,
  signal?: AbortSignal,
): Promise<ApiResponse<{ paper_id: string; sections: SectionOut[] }>> {
  return request(`/v1/papers/${encodeURIComponent(paperId)}/sections`, { signal });
}

export function getSummary(
  paperId: string,
  mode: SummaryMode,
  signal?: AbortSignal,
): Promise<ApiResponse<SummaryData>> {
  return request<SummaryData>(
    `/v1/papers/${encodeURIComponent(paperId)}/summary${toQuery({ mode })}`,
    { signal },
  );
}

export function getMethodology(
  paperId: string,
  signal?: AbortSignal,
): Promise<ApiResponse<MethodologyData>> {
  return request<MethodologyData>(`/v1/papers/${encodeURIComponent(paperId)}/methodology`, {
    signal,
  });
}

export function getResults(
  paperId: string,
  signal?: AbortSignal,
): Promise<ApiResponse<ResultsData>> {
  return request<ResultsData>(`/v1/papers/${encodeURIComponent(paperId)}/results`, { signal });
}

export function getFutureScope(
  paperId: string,
  includeLimitations: boolean,
  signal?: AbortSignal,
): Promise<ApiResponse<FutureScopeData>> {
  return request<FutureScopeData>(
    `/v1/papers/${encodeURIComponent(paperId)}/future-scope${toQuery({
      include_limitations: includeLimitations,
    })}`,
    { signal },
  );
}

export function askPaper(
  paperId: string,
  question: string,
  sections?: string[],
  signal?: AbortSignal,
): Promise<ApiResponse<AnswerData>> {
  return request<AnswerData>(`/v1/papers/${encodeURIComponent(paperId)}/ask`, {
    method: "POST",
    body: { question, sections },
    signal,
  });
}

export function getCitations(
  paperId: string,
  direction: CitationDirection,
  limit = 20,
  signal?: AbortSignal,
): Promise<ApiResponse<CitationsData>> {
  return request<CitationsData>(
    `/v1/papers/${encodeURIComponent(paperId)}/citations${toQuery({ direction, limit })}`,
    { signal },
  );
}

export function getImplementations(
  paperId: string,
  limit = 5,
  signal?: AbortSignal,
): Promise<ApiResponse<ImplementationsData>> {
  return request<ImplementationsData>(
    `/v1/papers/${encodeURIComponent(paperId)}/implementations${toQuery({ limit })}`,
    { signal },
  );
}

export function getLibrary(signal?: AbortSignal): Promise<ApiResponse<LibraryData>> {
  return request<LibraryData>("/v1/library", { signal });
}

export function saveToLibrary(
  paperId: string,
  savedFrom = "web",
  notes?: string,
): Promise<ApiResponse<LibraryItemOut>> {
  return request<LibraryItemOut>("/v1/library", {
    method: "POST",
    body: { paper_id: paperId, saved_from: savedFrom, notes },
  });
}

export function removeFromLibrary(
  paperId: string,
): Promise<ApiResponse<{ paper_id: string; removed: boolean }>> {
  return request(`/v1/library/${encodeURIComponent(paperId)}`, { method: "DELETE" });
}

export interface UploadMetadata {
  title?: string;
  authors?: string;
  year?: string;
  doi?: string;
  arxiv_id?: string;
}

export function uploadPdf(
  file: File,
  metadata: UploadMetadata = {},
  signal?: AbortSignal,
): Promise<ApiResponse<UploadData>> {
  const formData = new FormData();
  formData.append("file", file);
  for (const [key, value] of Object.entries(metadata)) {
    if (value && value.trim()) {
      formData.append(key, value.trim());
    }
  }
  return request<UploadData>("/v1/papers/upload", {
    method: "POST",
    formData,
    signal,
  });
}

export function getJob(jobId: string, signal?: AbortSignal): Promise<ApiResponse<JobOut>> {
  return request<JobOut>(`/v1/jobs/${encodeURIComponent(jobId)}`, { signal });
}

export function comparePapers(
  paperIds: string[],
  aspects?: string[],
  signal?: AbortSignal,
): Promise<ApiResponse<CompareMatrix>> {
  return request<CompareMatrix>("/v1/compare", {
    method: "POST",
    body: { paper_ids: paperIds, aspects },
    signal,
  });
}

export function getResearchGaps(
  values: { paperIds?: string[]; topic?: string; maxItems?: number },
  signal?: AbortSignal,
): Promise<ApiResponse<ResearchGapsData>> {
  return request<ResearchGapsData>("/v1/research-gaps", {
    method: "POST",
    body: {
      paper_ids: values.paperIds,
      topic: values.topic,
      max_items: values.maxItems ?? 10,
    },
    signal,
  });
}

export function explainEquation(
  paperId: string,
  equation: string,
  signal?: AbortSignal,
): Promise<ApiResponse<EquationExplanationData>> {
  return request<EquationExplanationData>(
    `/v1/papers/${encodeURIComponent(paperId)}/equations/explain`,
    {
      method: "POST",
      body: { equation },
      signal,
    },
  );
}

export function analyseProject(
  values: { summary: string; files?: string[] },
  signal?: AbortSignal,
): Promise<ApiResponse<ProjectAnalysis>> {
  return request<ProjectAnalysis>("/v1/projects/analyse", {
    method: "POST",
    body: { summary: values.summary, files: values.files },
    signal,
  });
}

export function suggestImprovements(
  values: { projectContext: ProjectAnalysis; paperIds: string[]; maxItems?: number },
  signal?: AbortSignal,
): Promise<ApiResponse<SuggestionsData>> {
  return request<SuggestionsData>("/v1/projects/suggestions", {
    method: "POST",
    body: {
      project_context: values.projectContext,
      paper_ids: values.paperIds,
      max_items: values.maxItems ?? 5,
    },
    signal,
  });
}

export function isIngestPending(data: unknown): data is IngestPendingData {
  if (data === null || typeof data !== "object") {
    return false;
  }
  const value = data as Record<string, unknown>;
  return (
    typeof value.job_id === "string" &&
    typeof value.paper_id === "string" &&
    typeof value.retry_after_seconds === "number"
  );
}

function sleep(ms: number, signal?: AbortSignal): Promise<void> {
  return new Promise((resolve, reject) => {
    if (signal?.aborted) {
      reject(new DOMException("Aborted", "AbortError"));
      return;
    }
    const timer = setTimeout(() => {
      signal?.removeEventListener("abort", onAbort);
      resolve();
    }, ms);
    const onAbort = () => {
      clearTimeout(timer);
      reject(new DOMException("Aborted", "AbortError"));
    };
    signal?.addEventListener("abort", onAbort, { once: true });
  });
}

const MAX_INGESTION_WAIT_MS = 15 * 60 * 1000;

export async function waitForJob(
  jobId: string,
  options: {
    signal?: AbortSignal;
    intervalSeconds?: number;
    onStatus?: (job: JobOut) => void;
  } = {},
): Promise<JobOut> {
  const startedAt = Date.now();
  for (;;) {
    const { envelope } = await getJob(jobId, options.signal);
    const job = envelope.data;
    if (!job) {
      throw new ApiError("The ingestion job returned no status.", { code: "JOB_UNAVAILABLE" });
    }
    options.onStatus?.(job);
    if (job.status === "done") {
      return job;
    }
    if (job.status === "failed") {
      throw new ApiError(job.error ?? "Ingestion failed.", {
        code: "INGESTION_FAILED",
        warnings: envelope.warnings,
      });
    }
    if (Date.now() - startedAt > MAX_INGESTION_WAIT_MS) {
      throw new ApiError(
        "Ingestion is taking longer than expected. Open the library again in a few minutes.",
        { code: "INGESTION_TIMEOUT" },
      );
    }
    await sleep(Math.max(1, options.intervalSeconds ?? 3) * 1000, options.signal);
  }
}

export async function withIngestion<T>(
  call: () => Promise<ApiResponse<T>>,
  options: {
    signal?: AbortSignal;
    onPending?: (pending: IngestPendingData) => void;
    onStatus?: (job: JobOut) => void;
  } = {},
): Promise<ApiResponse<T>> {
  let result = await call();
  if (!isIngestPending(result.envelope.data)) {
    return result;
  }

  const pending = result.envelope.data;
  options.onPending?.(pending);
  await waitForJob(pending.job_id, {
    signal: options.signal,
    intervalSeconds: pending.retry_after_seconds || 3,
    onStatus: options.onStatus,
  });

  result = await call();
  if (isIngestPending(result.envelope.data)) {
    throw new ApiError("The paper is still being indexed. Try again in a moment.", {
      code: "INGESTION_PENDING",
      warnings: result.envelope.warnings,
    });
  }
  return result;
}
