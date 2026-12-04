import type {
  Envelope,
  LibraryData,
  LibraryItemOut,
  PaperOut,
  SearchData,
  WarningMessage,
} from "../../../shared/api/types";
import { detectPaper, normalizeTitle, type DetectedPaper } from "../shared/detection";
import type {
  ActiveContextResult,
  ApiFailure,
  ApiResult,
  ConnectionResult,
  ContentMessage,
  DetectPageResponse,
  ExtensionMessage,
  ResolveOutcome,
  ResolveVia,
  SaveOutcome,
  SelectionResponse,
  SelectionResult,
  SettingsInfo,
  SettingsResult,
  TrayItem,
  TrayResult,
} from "../shared/protocol";
import { DEFAULT_BASE_URL, MAX_TRAY_ITEMS } from "../shared/protocol";

const TOKEN_KEY = "researchbridge.token";
const BASE_URL_KEY = "researchbridge.baseUrl";
const TRAY_KEY = "researchbridge.tray";

interface StoredSettings {
  token: string;
  baseUrl: string;
}

function normalizeBaseUrl(value: string): string {
  return (value.trim() || DEFAULT_BASE_URL).replace(/\/+$/, "");
}

function validBaseUrl(value: string): boolean {
  try {
    const parsed = new URL(value);
    return parsed.protocol === "http:" || parsed.protocol === "https:";
  } catch {
    return false;
  }
}

async function readSettings(): Promise<StoredSettings> {
  const stored = await chrome.storage.local.get([TOKEN_KEY, BASE_URL_KEY]);
  return {
    token: typeof stored[TOKEN_KEY] === "string" ? stored[TOKEN_KEY] : "",
    baseUrl: normalizeBaseUrl(
      typeof stored[BASE_URL_KEY] === "string" ? stored[BASE_URL_KEY] : DEFAULT_BASE_URL,
    ),
  };
}

async function publicSettings(): Promise<SettingsInfo> {
  const settings = await readSettings();
  return { hasToken: Boolean(settings.token), baseUrl: settings.baseUrl };
}

function failure(code: string, message: string): ApiFailure {
  return { code, message };
}

async function apiRequest<T>(
  path: string,
  options: {
    method?: "GET" | "POST" | "DELETE";
    body?: unknown;
  } = {},
): Promise<ApiResult<T>> {
  const settings = await readSettings();
  if (!settings.token) {
    return {
      ok: false,
      error: failure(
        "NO_TOKEN",
        "Add your ResearchBridge API token in the side panel Settings tab.",
      ),
    };
  }
  if (!path.startsWith("/v1/")) {
    return { ok: false, error: failure("BAD_REQUEST", "Unsupported API path.") };
  }

  const headers: Record<string, string> = {
    Accept: "application/json",
    Authorization: `Bearer ${settings.token}`,
  };
  let body: string | undefined;
  if (options.body !== undefined) {
    headers["Content-Type"] = "application/json";
    body = JSON.stringify(options.body);
  }

  let response: Response;
  try {
    response = await fetch(`${settings.baseUrl}${path}`, {
      method: options.method ?? "GET",
      headers,
      body,
    });
  } catch {
    return {
      ok: false,
      error: failure(
        "NETWORK_ERROR",
        `Could not reach the API at ${settings.baseUrl}. Is the backend running, and is this extension origin allowed by CORS_ORIGINS / CORS_ORIGIN_REGEX?`,
      ),
    };
  }

  let payload: Envelope<T> | null = null;
  try {
    payload = (await response.json()) as Envelope<T>;
  } catch {
    payload = null;
  }

  if (payload === null) {
    return {
      ok: false,
      httpStatus: response.status,
      error: failure(
        "BAD_RESPONSE",
        `The API returned an unreadable response (HTTP ${response.status}).`,
      ),
    };
  }

  if (payload.status === "error" || !response.ok) {
    return {
      ok: false,
      httpStatus: response.status,
      error: {
        code: payload.error?.code ?? "REQUEST_FAILED",
        message: payload.error?.message ?? `Request failed (HTTP ${response.status}).`,
        httpStatus: response.status,
        warnings: payload.warnings ?? [],
      },
    };
  }

  return { ok: true, envelope: payload, httpStatus: response.status };
}

async function resolveDetected(detected: DetectedPaper): Promise<ResolveOutcome> {
  const warnings: WarningMessage[] = [];
  const attempts: Array<{ via: ResolveVia; body: Record<string, string> }> = [];

  // For a PDF tab, send the PDF URL to the backend. The backend only accepts
  // arXiv/DOI URLs here; publisher PDFs fall through to exact-title search.
  if (detected.isPdf && detected.pdfUrl) {
    attempts.push({ via: "pdf_url", body: { url: detected.pdfUrl } });
  }
  if (detected.arxivId) {
    attempts.push({ via: "arxiv", body: { arxiv_id: detected.arxivId } });
  }
  if (detected.doi) {
    attempts.push({ via: "doi", body: { doi: detected.doi } });
  }

  let lastError: ApiFailure | undefined;
  for (const attempt of attempts) {
    const result = await apiRequest<PaperOut>("/v1/papers/resolve", {
      method: "POST",
      body: attempt.body,
    });
    if (result.ok && result.envelope?.data) {
      return {
        ok: true,
        paper: result.envelope.data,
        warnings: [...warnings, ...(result.envelope.warnings ?? [])],
        resolvedVia: attempt.via,
      };
    }
    if (result.error) {
      lastError = result.error;
      warnings.push(...(result.error.warnings ?? []));
    }
  }

  // Exact-title fallback. Only a normalized exact match is accepted; a fuzzy
  // result could save the wrong paper to the shared library.
  if (detected.title) {
    const query = encodeURIComponent(detected.title);
    const search = await apiRequest<SearchData>(`/v1/papers/search?query=${query}&limit=10`);
    if (search.ok && search.envelope?.data) {
      const wanted = normalizeTitle(detected.title);
      const exact = search.envelope.data.results.filter(
        (result) => normalizeTitle(result.title) === wanted,
      );
      if (exact.length === 1) {
        const detail = await apiRequest<PaperOut>(
          `/v1/papers/${encodeURIComponent(exact[0].paper_id)}`,
        );
        if (detail.ok && detail.envelope?.data) {
          return {
            ok: true,
            paper: detail.envelope.data,
            warnings: [
              ...(search.envelope.warnings ?? []),
              ...(detail.envelope.warnings ?? []),
              {
                code: "TITLE_MATCH",
                message: `Resolved by exact title match: "${exact[0].title}".`,
              },
            ],
            resolvedVia: "title_match",
          };
        }
        if (detail.error) {
          lastError = detail.error;
        }
      } else if (exact.length > 1) {
        return {
          ok: false,
          warnings: search.envelope.warnings ?? [],
          error: failure(
            "AMBIGUOUS_TITLE",
            `${exact.length} papers have this exact title. Open a DOI or arXiv version instead.`,
          ),
        };
      } else {
        lastError = failure(
          "TITLE_NOT_FOUND",
          "No paper with this exact title was found. Open the paper's DOI or arXiv page.",
        );
      }
    } else if (search.error) {
      lastError = search.error;
      warnings.push(...(search.error.warnings ?? []));
    }
  }

  return {
    ok: false,
    warnings,
    error:
      lastError ??
      failure("NOT_RESOLVED", "No supported paper identifier was found on this page."),
  };
}

async function savePaper(
  detected: DetectedPaper | undefined,
  paperId: string | undefined,
): Promise<SaveOutcome> {
  let id = paperId;
  let paper: PaperOut | undefined;
  let warnings: WarningMessage[] = [];

  if (!id) {
    if (!detected) {
      return {
        ok: false,
        warnings,
        error: failure("NO_PAPER", "No detected paper to save."),
      };
    }
    const resolved = await resolveDetected(detected);
    if (!resolved.ok || !resolved.paper) {
      return { ok: false, warnings: resolved.warnings, error: resolved.error };
    }
    id = resolved.paper.id;
    paper = resolved.paper;
    warnings = resolved.warnings;
  }

  const result = await apiRequest<LibraryItemOut>("/v1/library", {
    method: "POST",
    body: { paper_id: id, saved_from: "extension" },
  });
  if (!result.ok || !result.envelope?.data) {
    return {
      ok: false,
      warnings: [...warnings, ...(result.error?.warnings ?? [])],
      error: result.error,
    };
  }

  return {
    ok: true,
    item: result.envelope.data,
    paper: result.envelope.data.paper ?? paper,
    warnings: [...warnings, ...(result.envelope.warnings ?? [])],
  };
}

async function getActiveContext(): Promise<ActiveContextResult> {
  let tab: chrome.tabs.Tab | undefined;
  try {
    [tab] = await chrome.tabs.query({ active: true, lastFocusedWindow: true });
  } catch {
    return { ok: false, error: "The active tab could not be read." };
  }
  if (!tab?.id) {
    return { ok: false, error: "No active tab is available." };
  }

  try {
    const response = (await chrome.tabs.sendMessage(tab.id, {
      type: "DETECT_PAGE",
    } satisfies ContentMessage)) as DetectPageResponse | undefined;
    if (response?.detected) {
      return { ok: true, tabId: tab.id, detected: response.detected };
    }
  } catch {
    // No content script: Chrome's PDF viewer or an unsupported page. Fall back
    // to URL-only detection; this is still local and sends nothing.
  }

  const url = tab.url ?? "";
  if (!url) {
    return {
      ok: false,
      tabId: tab.id,
      error: "This page cannot be read. Open the side panel from a supported paper page.",
    };
  }
  return {
    ok: true,
    tabId: tab.id,
    detected: detectPaper({
      url,
      documentTitle: tab.title,
      meta: {},
      jsonLd: [],
    }),
  };
}

async function getSelection(): Promise<SelectionResult> {
  let tab: chrome.tabs.Tab | undefined;
  try {
    [tab] = await chrome.tabs.query({ active: true, lastFocusedWindow: true });
  } catch {
    return { ok: false, error: "The active tab could not be read." };
  }
  if (!tab?.id) {
    return { ok: false, error: "No active tab is available." };
  }
  try {
    const response = (await chrome.tabs.sendMessage(tab.id, {
      type: "GET_SELECTION",
    } satisfies ContentMessage)) as SelectionResponse | undefined;
    return { ok: true, tabId: tab.id, selection: response?.selection ?? "" };
  } catch {
    return {
      ok: false,
      tabId: tab.id,
      error: "Highlight to explain is available on supported paper pages.",
    };
  }
}

function isTrayItem(value: unknown): value is TrayItem {
  if (value === null || typeof value !== "object") {
    return false;
  }
  const item = value as Record<string, unknown>;
  return typeof item.paper_id === "string" && typeof item.title === "string";
}

async function readTray(): Promise<TrayItem[]> {
  const stored = await chrome.storage.local.get(TRAY_KEY);
  const value = stored[TRAY_KEY];
  if (!Array.isArray(value)) {
    return [];
  }
  return value.filter(isTrayItem).slice(0, MAX_TRAY_ITEMS);
}

async function writeTray(items: TrayItem[]): Promise<TrayItem[]> {
  const next = items.slice(0, MAX_TRAY_ITEMS);
  await chrome.storage.local.set({ [TRAY_KEY]: next });
  return next;
}

async function addToTray(item: TrayItem): Promise<TrayResult> {
  const items = await readTray();
  if (items.some((existing) => existing.paper_id === item.paper_id)) {
    return { ok: true, items };
  }
  if (items.length >= MAX_TRAY_ITEMS) {
    return {
      ok: false,
      items,
      error: failure(
        "TRAY_FULL",
        `Compare supports up to ${MAX_TRAY_ITEMS} papers. Remove one before adding another.`,
      ),
    };
  }
  return { ok: true, items: await writeTray([...items, item]) };
}

async function removeFromTray(paperId: string): Promise<TrayResult> {
  const items = await readTray();
  return { ok: true, items: await writeTray(items.filter((item) => item.paper_id !== paperId)) };
}

async function saveSettings(message: {
  token?: string;
  baseUrl?: string;
}): Promise<SettingsResult> {
  const current = await readSettings();
  const baseUrl = message.baseUrl ? normalizeBaseUrl(message.baseUrl) : current.baseUrl;
  if (!validBaseUrl(baseUrl)) {
    return {
      ok: false,
      error: failure("INVALID_SETTINGS", "Enter a valid http:// or https:// API base URL."),
    };
  }
  const token = message.token?.trim() ? message.token.trim() : current.token;
  await chrome.storage.local.set({
    [BASE_URL_KEY]: baseUrl,
    [TOKEN_KEY]: token,
  });
  return { ok: true, settings: { hasToken: Boolean(token), baseUrl } };
}

async function clearToken(): Promise<SettingsInfo> {
  await chrome.storage.local.remove(TOKEN_KEY);
  return publicSettings();
}

async function testConnection(): Promise<ConnectionResult> {
  const settings = await readSettings();
  if (!settings.token) {
    return {
      ok: false,
      message: "Add your API token first.",
    };
  }
  const result = await apiRequest<LibraryData>("/v1/library");
  if (!result.ok) {
    return { ok: false, message: result.error?.message ?? "The connection test failed." };
  }
  const count = result.envelope?.data?.items.length ?? 0;
  return {
    ok: true,
    message: `Connected to ${settings.baseUrl}. The library returned ${count} saved ${
      count === 1 ? "paper" : "papers"
    }.`,
    paperCount: count,
  };
}

async function handleMessage(message: ExtensionMessage): Promise<unknown> {
  switch (message.type) {
    case "GET_ACTIVE_CONTEXT":
      return getActiveContext();
    case "GET_SELECTION":
      return getSelection();
    case "GET_SETTINGS":
      return publicSettings();
    case "SAVE_SETTINGS":
      return saveSettings(message);
    case "CLEAR_TOKEN":
      return clearToken();
    case "TEST_CONNECTION":
      return testConnection();
    case "RESOLVE_PAPER":
      return resolveDetected(message.detected);
    case "SAVE_PAPER":
      return savePaper(message.detected, message.paperId);
    case "API_REQUEST":
      return apiRequest(message.path, { method: message.method, body: message.body });
    case "GET_TRAY":
      return { ok: true, items: await readTray() } satisfies TrayResult;
    case "ADD_TO_TRAY":
      return addToTray(message.item);
    case "REMOVE_FROM_TRAY":
      return removeFromTray(message.paperId);
    case "CLEAR_TRAY":
      return { ok: true, items: await writeTray([]) } satisfies TrayResult;
    default:
      return { ok: false, error: failure("BAD_MESSAGE", "Unsupported extension message.") };
  }
}

chrome.runtime.onMessage.addListener(
  (message: ExtensionMessage, _sender, sendResponse: (response: unknown) => void) => {
    handleMessage(message)
      .then(sendResponse)
      .catch((error: unknown) => {
        sendResponse({
          ok: false,
          error: failure(
            "EXTENSION_ERROR",
            error instanceof Error ? error.message : "An unexpected extension error occurred.",
          ),
        });
      });
    return true;
  },
);
