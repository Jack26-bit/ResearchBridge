import type {
  AnswerData,
  ApiResponse,
  CompareMatrix,
  EquationExplanationData,
  FutureScopeData,
  ImplementationsData,
  IngestPendingData,
  JobOut,
  LibraryData,
  LibraryItemOut,
  PaperOut,
  ResearchGapsData,
  SearchData,
  SummaryData,
  SummaryMode,
  WarningMessage,
} from "../../../shared/api/types";
import type {
  ActiveContextResult,
  ApiResult,
  ConnectionResult,
  ResolveOutcome,
  SaveOutcome,
  SelectionResult,
  SettingsInfo,
  SettingsResult,
  TrayItem,
  TrayResult,
} from "../shared/protocol";
import { sendRuntimeMessage } from "../shared/messaging";
import type { DetectedPaper } from "../shared/detection";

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
}

async function request<T>(path: string, options: RequestOptions = {}): Promise<ApiResponse<T>> {
  let result: ApiResult<T>;
  try {
    result = await sendRuntimeMessage<ApiResult<T>>({
      type: "API_REQUEST",
      path,
      method: options.method,
      body: options.body,
    });
  } catch (error) {
    throw asApiError(error);
  }
  if (!result.ok || !result.envelope) {
    throw new ApiError(result.error?.message ?? "The request failed.", {
      code: result.error?.code ?? "REQUEST_FAILED",
      httpStatus: result.error?.httpStatus ?? result.httpStatus ?? 0,
      warnings: result.error?.warnings ?? [],
    });
  }
  return { envelope: result.envelope, httpStatus: result.httpStatus ?? 200 };
}

function toQuery(params: Record<string, string | number | boolean | undefined>): string {
  const search = new URLSearchParams();
  for (const [key, value] of Object.entries(params)) {
    if (value === undefined || value === "") {
      continue;
    }
    search.set(key, String(value));
  }
  const text = search.toString();
  return text ? `?${text}` : "";
}

export function searchPapers(query: string, limit = 10): Promise<ApiResponse<SearchData>> {
  return request<SearchData>(
    `/v1/papers/search${toQuery({ query, limit })}`,
  );
}

export function getPaper(paperId: string): Promise<ApiResponse<PaperOut>> {
  return request<PaperOut>(`/v1/papers/${encodeURIComponent(paperId)}`);
}

export function getSummary(
  paperId: string,
  mode: SummaryMode,
): Promise<ApiResponse<SummaryData>> {
  return request<SummaryData>(
    `/v1/papers/${encodeURIComponent(paperId)}/summary${toQuery({ mode })}`,
  );
}

export function getFutureScope(
  paperId: string,
  includeLimitations: boolean,
): Promise<ApiResponse<FutureScopeData>> {
  return request<FutureScopeData>(
    `/v1/papers/${encodeURIComponent(paperId)}/future-scope${toQuery({
      include_limitations: includeLimitations,
    })}`,
  );
}

export function askPaper(
  paperId: string,
  question: string,
): Promise<ApiResponse<AnswerData>> {
  return request<AnswerData>(`/v1/papers/${encodeURIComponent(paperId)}/ask`, {
    method: "POST",
    body: { question },
  });
}

export function explainEquation(
  paperId: string,
  equation: string,
): Promise<ApiResponse<EquationExplanationData>> {
  return request<EquationExplanationData>(
    `/v1/papers/${encodeURIComponent(paperId)}/equations/explain`,
    { method: "POST", body: { equation } },
  );
}

export function getImplementations(
  paperId: string,
  limit = 5,
): Promise<ApiResponse<ImplementationsData>> {
  return request<ImplementationsData>(
    `/v1/papers/${encodeURIComponent(paperId)}/implementations${toQuery({ limit })}`,
  );
}

export function getLibrary(): Promise<ApiResponse<LibraryData>> {
  return request<LibraryData>("/v1/library");
}

export function comparePapers(
  paperIds: string[],
  aspects: string[],
): Promise<ApiResponse<CompareMatrix>> {
  return request<CompareMatrix>("/v1/compare", {
    method: "POST",
    body: { paper_ids: paperIds, aspects },
  });
}

export function getResearchGaps(
  paperIds: string[],
  maxItems = 20,
): Promise<ApiResponse<ResearchGapsData>> {
  return request<ResearchGapsData>("/v1/research-gaps", {
    method: "POST",
    body: { paper_ids: paperIds, max_items: maxItems },
  });
}

export function getJob(jobId: string): Promise<ApiResponse<JobOut>> {
  return request<JobOut>(`/v1/jobs/${encodeURIComponent(jobId)}`);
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

function sleep(ms: number): Promise<void> {
  return new Promise((resolve) => {
    setTimeout(resolve, ms);
  });
}

const MAX_INGESTION_WAIT_MS = 15 * 60 * 1000;

export async function waitForJob(
  jobId: string,
  options: {
    intervalSeconds?: number;
    onStatus?: (job: JobOut) => void;
  } = {},
): Promise<JobOut> {
  const startedAt = Date.now();
  for (;;) {
    const { envelope } = await getJob(jobId);
    const job = envelope.data;
    if (!job) {
      throw new ApiError("The ingestion job returned no status.", {
        code: "JOB_UNAVAILABLE",
      });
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
        "Ingestion is taking longer than expected. Try again in a few minutes.",
        { code: "INGESTION_TIMEOUT" },
      );
    }
    await sleep(Math.max(1, options.intervalSeconds ?? 3) * 1000);
  }
}

export async function withIngestion<T>(
  call: () => Promise<ApiResponse<T>>,
  options: {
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

export async function resolveDetected(detected: DetectedPaper): Promise<ResolveOutcome> {
  try {
    return await sendRuntimeMessage<ResolveOutcome>({ type: "RESOLVE_PAPER", detected });
  } catch (error) {
    throw asApiError(error);
  }
}

export async function saveDetected(detected: DetectedPaper): Promise<SaveOutcome> {
  try {
    return await sendRuntimeMessage<SaveOutcome>({ type: "SAVE_PAPER", detected });
  } catch (error) {
    throw asApiError(error);
  }
}

export async function savePaperId(paperId: string): Promise<SaveOutcome> {
  try {
    return await sendRuntimeMessage<SaveOutcome>({ type: "SAVE_PAPER", paperId });
  } catch (error) {
    throw asApiError(error);
  }
}

export async function getSettings(): Promise<SettingsInfo> {
  return sendRuntimeMessage<SettingsInfo>({ type: "GET_SETTINGS" });
}

export async function saveSettings(values: {
  token?: string;
  baseUrl?: string;
}): Promise<SettingsResult> {
  return sendRuntimeMessage<SettingsResult>({ type: "SAVE_SETTINGS", ...values });
}

export async function clearToken(): Promise<SettingsInfo> {
  return sendRuntimeMessage<SettingsInfo>({ type: "CLEAR_TOKEN" });
}

export async function testConnection(): Promise<ConnectionResult> {
  return sendRuntimeMessage<ConnectionResult>({ type: "TEST_CONNECTION" });
}

export async function getActiveContext(): Promise<ActiveContextResult> {
  return sendRuntimeMessage<ActiveContextResult>({ type: "GET_ACTIVE_CONTEXT" });
}

export async function getSelection(): Promise<SelectionResult> {
  return sendRuntimeMessage<SelectionResult>({ type: "GET_SELECTION" });
}

export async function getTray(): Promise<TrayResult> {
  return sendRuntimeMessage<TrayResult>({ type: "GET_TRAY" });
}

export async function addToTray(item: TrayItem): Promise<TrayResult> {
  return sendRuntimeMessage<TrayResult>({ type: "ADD_TO_TRAY", item });
}

export async function removeFromTray(paperId: string): Promise<TrayResult> {
  return sendRuntimeMessage<TrayResult>({ type: "REMOVE_FROM_TRAY", paperId });
}

export async function clearTray(): Promise<TrayResult> {
  return sendRuntimeMessage<TrayResult>({ type: "CLEAR_TRAY" });
}

export type { LibraryItemOut };
