import { useCallback, useEffect, useMemo, useState } from "react";
import type { PaperOut, SourceRef, WarningMessage } from "../../../shared/api/types";
import { Tabs, type TabDefinition } from "../../../shared/components/Tabs";
import { getRequestedTab } from "../shared/messaging";
import type {
  ActiveContextResult,
  RequestedTab,
  SettingsInfo,
  TrayItem,
} from "../shared/protocol";
import { MAX_TRAY_ITEMS } from "../shared/protocol";
import {
  addToTray,
  ApiError,
  asApiError,
  clearTray,
  getActiveContext,
  getSettings,
  getTray,
  removeFromTray,
  resolveDetected,
  saveDetected,
  savePaperId,
} from "./api";
import { PaperCard } from "./components/PaperCard";
import { EmptyState } from "./components/States";
import { AskTab } from "./tabs/AskTab";
import { CodeTab } from "./tabs/CodeTab";
import { CompareTab } from "./tabs/CompareTab";
import { FutureScopeTab } from "./tabs/FutureScopeTab";
import { SettingsTab } from "./tabs/SettingsTab";
import { SummaryTab } from "./tabs/SummaryTab";

const TABS: TabDefinition[] = [
  { id: "summary", label: "Summary" },
  { id: "ask", label: "Ask" },
  { id: "future", label: "Future scope" },
  { id: "code", label: "Code" },
  { id: "compare", label: "Compare" },
];

type Notice = { tone: "success" | "warning" | "danger"; message: string };

function mergeWarnings(
  current: WarningMessage[],
  incoming: WarningMessage[],
): WarningMessage[] {
  const seen = new Set(current.map((warning) => `${warning.code}\u0000${warning.message}`));
  return [
    ...current,
    ...incoming.filter((warning) => !seen.has(`${warning.code}\u0000${warning.message}`)),
  ];
}

export function App() {
  const [settings, setSettings] = useState<SettingsInfo | null>(null);
  const [activeTab, setActiveTab] = useState<RequestedTab>("summary");
  const [context, setContext] = useState<ActiveContextResult | null>(null);
  const [contextLoading, setContextLoading] = useState(true);
  const [contextError, setContextError] = useState<string | null>(null);
  const [paper, setPaper] = useState<PaperOut | null>(null);
  const [paperWarnings, setPaperWarnings] = useState<WarningMessage[]>([]);
  const [paperLoading, setPaperLoading] = useState(false);
  const [paperError, setPaperError] = useState<ApiError | null>(null);
  const [saveState, setSaveState] = useState<"idle" | "saving" | "saved">("idle");
  const [saveError, setSaveError] = useState<ApiError | null>(null);
  const [notice, setNotice] = useState<Notice | null>(null);
  const [tray, setTray] = useState<TrayItem[]>([]);
  const [refreshToken, setRefreshToken] = useState(0);

  const refreshContext = useCallback(async () => {
    setContextLoading(true);
    setContextError(null);
    try {
      const result = await getActiveContext();
      if (!result.ok || !result.detected) {
        setContext(null);
        setContextError(result.error ?? "No paper was detected on this page.");
        return;
      }
      setContext(result);
    } catch (error) {
      setContext(null);
      setContextError(asApiError(error).message);
    } finally {
      setContextLoading(false);
    }
  }, []);

  useEffect(() => {
    void refreshContext();
  }, [refreshContext, refreshToken]);

  useEffect(() => {
    void getSettings()
      .then(setSettings)
      .catch(() => setSettings(null));
    void getTray()
      .then((result) => setTray(result.items))
      .catch(() => setTray([]));
  }, []);

  useEffect(() => {
    void getRequestedTab().then((requested) => {
      if (requested) {
        setActiveTab(requested);
      }
    });
    const listener = (
      changes: Record<string, chrome.storage.StorageChange>,
      areaName: string,
    ) => {
      if (areaName !== "session") {
        return;
      }
      const value = changes["researchbridge.requestedTab"]?.newValue;
      if (
        value === "summary" ||
        value === "ask" ||
        value === "future" ||
        value === "code" ||
        value === "compare" ||
        value === "settings"
      ) {
        setActiveTab(value);
      }
    };
    chrome.storage.onChanged.addListener(listener);
    return () => chrome.storage.onChanged.removeListener(listener);
  }, []);

  const detectedKey = context?.detected
    ? [
        context.detected.pageUrl,
        context.detected.arxivId ?? "",
        context.detected.doi ?? "",
        context.detected.title ?? "",
      ].join("|")
    : "";

  useEffect(() => {
    setPaper(null);
    setPaperWarnings([]);
    setPaperError(null);
    setSaveState("idle");
    setSaveError(null);
    setNotice(null);
  }, [detectedKey]);

  const sources = useMemo<SourceRef[]>(() => {
    if (!paper) {
      return [];
    }
    const url =
      paper.url ??
      (paper.doi
        ? `https://doi.org/${paper.doi}`
        : paper.arxiv_id
          ? `https://arxiv.org/abs/${paper.arxiv_id}`
          : null);
    return [{ paper_id: paper.id, title: paper.title, url }];
  }, [paper]);

  async function loadPaper(): Promise<PaperOut | null> {
    if (!context?.detected) {
      return null;
    }
    setPaperLoading(true);
    setPaperError(null);
    setPaperWarnings([]);
    setNotice(null);
    try {
      const outcome = await resolveDetected(context.detected);
      if (!outcome.ok || !outcome.paper) {
        throw new ApiError(
          outcome.error?.message ?? "The paper could not be resolved from this page.",
          {
            code: outcome.error?.code,
            httpStatus: outcome.error?.httpStatus,
            warnings: outcome.warnings,
          },
        );
      }
      setPaper(outcome.paper);
      setPaperWarnings(outcome.warnings);
      setSaveState("idle");
      return outcome.paper;
    } catch (error) {
      setPaperError(asApiError(error));
      return null;
    } finally {
      setPaperLoading(false);
    }
  }

  async function saveCurrent() {
    const detected = context?.detected;
    if (!detected && !paper) {
      return;
    }
    setSaveState("saving");
    setSaveError(null);
    setNotice(null);
    try {
      const outcome = paper
        ? await savePaperId(paper.id)
        : detected
          ? await saveDetected(detected)
          : null;
      if (!outcome || !outcome.ok || !outcome.paper) {
        throw new Error(outcome?.error?.message ?? "The paper could not be saved.");
      }
      setPaper((current) => current ?? outcome.paper ?? null);
      setPaperWarnings((current) => mergeWarnings(current, outcome.warnings));
      setSaveState("saved");
      setNotice({
        tone: "success",
        message: "Saved to your ResearchBridge library. The MCP server can retrieve it now.",
      });
    } catch (error) {
      setSaveError(asApiError(error));
      setSaveState("idle");
    }
  }

  async function addCurrent() {
    let current = paper;
    if (!current) {
      current = await loadPaper();
    }
    if (!current) {
      return;
    }
    try {
      const result = await addToTray({
        paper_id: current.id,
        title: current.title,
        year: current.year,
      });
      setTray(result.items);
      setNotice(
        result.ok
          ? {
              tone: "success",
              message: `Added to the compare tray (${result.items.length} of ${MAX_TRAY_ITEMS}).`,
            }
          : {
              tone: "warning",
              message: result.error?.message ?? "The paper could not be added to the tray.",
            },
      );
    } catch (error) {
      setNotice({ tone: "danger", message: asApiError(error).message });
    }
  }

  async function removeTrayItem(paperId: string) {
    try {
      const result = await removeFromTray(paperId);
      setTray(result.items);
    } catch (error) {
      setNotice({ tone: "danger", message: asApiError(error).message });
    }
  }

  async function clearTrayItems() {
    try {
      const result = await clearTray();
      setTray(result.items);
    } catch (error) {
      setNotice({ tone: "danger", message: asApiError(error).message });
    }
  }

  const showPaperPrompt =
    activeTab !== "settings" &&
    !paper &&
    context?.detected?.supported === true;

  return (
    <div className="ext-app">
      <header className="ext-header">
        <div className="ext-brand">
          <span className="ext-brand__mark" aria-hidden="true">
            RB
          </span>
          <div>
            <strong>ResearchBridge</strong>
            <span className="ext-brand__sub">Evidence-first reading</span>
          </div>
        </div>
        <div className="ext-header__actions">
          <span className={`badge ${settings?.hasToken ? "badge--success" : "badge--warning"}`}>
            {settings?.hasToken ? "Token set" : "No token"}
          </span>
          <button
            type="button"
            className="button button--ghost button--small"
            onClick={() => setActiveTab("settings")}
            aria-pressed={activeTab === "settings"}
          >
            Settings
          </button>
        </div>
      </header>

      <main className="ext-main">
        {activeTab === "settings" ? (
          <>
            <div className="toolbar toolbar--end">
              <button
                type="button"
                className="button button--ghost button--small"
                onClick={() => setActiveTab("summary")}
              >
                Back to paper
              </button>
            </div>
            <SettingsTab settings={settings} onSaved={setSettings} />
          </>
        ) : (
          <>
            <PaperCard
              context={context}
              contextLoading={contextLoading}
              contextError={contextError}
              paper={paper}
              paperLoading={paperLoading}
              paperError={paperError}
              warnings={paperWarnings}
              saveState={saveState}
              saveError={saveError}
              notice={notice}
              onRefresh={() => setRefreshToken((current) => current + 1)}
              onLoad={() => void loadPaper()}
              onSave={() => void saveCurrent()}
              onCompare={() => void addCurrent()}
              onOpenSettings={() => setActiveTab("settings")}
            />

            {paper ? (
              <>
                <Tabs
                  tabs={TABS}
                  active={activeTab}
                  onChange={(id) => setActiveTab(id as RequestedTab)}
                  label="Paper sections"
                />
                <div className="ext-panel" role="tabpanel">
                  {activeTab === "summary" ? (
                    <SummaryTab paper={paper} sources={sources} />
                  ) : null}
                  {activeTab === "ask" ? <AskTab paper={paper} sources={sources} /> : null}
                  {activeTab === "future" ? (
                    <FutureScopeTab paper={paper} sources={sources} />
                  ) : null}
                  {activeTab === "code" ? <CodeTab paper={paper} /> : null}
                  {activeTab === "compare" ? (
                    <CompareTab
                      paper={paper}
                      tray={tray}
                      onAddCurrent={() => void addCurrent()}
                      onRemove={(paperId) => void removeTrayItem(paperId)}
                      onClear={() => void clearTrayItems()}
                    />
                  ) : null}
                </div>
              </>
            ) : null}

            {showPaperPrompt ? (
              <EmptyState
                title="Load this paper to start"
                action={
                  <button
                    type="button"
                    className="button button--primary"
                    onClick={() => void loadPaper()}
                    disabled={paperLoading}
                  >
                    {paperLoading ? "Loading…" : "Load paper"}
                  </button>
                }
              >
                Summary, Ask, Future scope, Code and Compare become available after the paper is
                resolved. Nothing is sent to the API until you click Load or another action.
              </EmptyState>
            ) : null}
          </>
        )}
      </main>
    </div>
  );
}
