import type {
  Envelope,
  LibraryItemOut,
  PaperOut,
  WarningMessage,
} from "../../../shared/api/types";
import type { DetectedPaper } from "./detection";

export type RequestedTab =
  | "summary"
  | "ask"
  | "future"
  | "code"
  | "compare"
  | "settings";

export interface ApiFailure {
  code: string;
  message: string;
  httpStatus?: number;
  warnings?: WarningMessage[];
}

export interface ApiResult<T> {
  ok: boolean;
  envelope?: Envelope<T>;
  httpStatus?: number;
  error?: ApiFailure;
}

export interface SettingsInfo {
  hasToken: boolean;
  baseUrl: string;
}

export interface SettingsResult {
  ok: boolean;
  settings?: SettingsInfo;
  error?: ApiFailure;
}

export interface TrayItem {
  paper_id: string;
  title: string;
  year?: number | null;
}

export type ResolveVia = "arxiv" | "doi" | "pdf_url" | "title_match";

export interface ResolveOutcome {
  ok: boolean;
  paper?: PaperOut;
  warnings: WarningMessage[];
  resolvedVia?: ResolveVia;
  error?: ApiFailure;
}

export interface SaveOutcome {
  ok: boolean;
  item?: LibraryItemOut;
  paper?: PaperOut;
  warnings: WarningMessage[];
  error?: ApiFailure;
}

export interface ActiveContextResult {
  ok: boolean;
  tabId?: number;
  detected?: DetectedPaper;
  error?: string;
}

export interface SelectionResult {
  ok: boolean;
  tabId?: number;
  selection?: string;
  error?: string;
}

export interface TrayResult {
  ok: boolean;
  items: TrayItem[];
  error?: ApiFailure;
}

export interface ConnectionResult {
  ok: boolean;
  message: string;
  paperCount?: number;
}

export type ExtensionMessage =
  | { type: "GET_ACTIVE_CONTEXT" }
  | { type: "GET_SELECTION" }
  | { type: "GET_SETTINGS" }
  | { type: "SAVE_SETTINGS"; token?: string; baseUrl?: string }
  | { type: "CLEAR_TOKEN" }
  | { type: "TEST_CONNECTION" }
  | { type: "RESOLVE_PAPER"; detected: DetectedPaper }
  | { type: "SAVE_PAPER"; detected?: DetectedPaper; paperId?: string }
  | {
      type: "API_REQUEST";
      path: string;
      method?: "GET" | "POST" | "DELETE";
      body?: unknown;
    }
  | { type: "GET_TRAY" }
  | { type: "ADD_TO_TRAY"; item: TrayItem }
  | { type: "REMOVE_FROM_TRAY"; paperId: string }
  | { type: "CLEAR_TRAY" };

export type ContentMessage =
  | { type: "DETECT_PAGE" }
  | { type: "GET_SELECTION" };

export interface DetectPageResponse {
  detected: DetectedPaper;
}

export interface SelectionResponse {
  selection: string;
}

export const DEFAULT_BASE_URL = "http://localhost:8000";
export const MAX_TRAY_ITEMS = 6;
