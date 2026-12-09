import { useEffect, useState } from "react";
import { formatAuthors, humanize } from "../../../shared/lib/format";
import type { ActiveContextResult, SettingsInfo } from "../shared/protocol";
import { openSidePanel } from "../shared/messaging";
import { asApiError, getActiveContext, getSettings, saveDetected } from "../sidepanel/api";
import { InlineNotice, LoadingState } from "../sidepanel/components/States";

export function Popup() {
  const [settings, setSettings] = useState<SettingsInfo | null>(null);
  const [context, setContext] = useState<ActiveContextResult | null>(null);
  const [loading, setLoading] = useState(true);
  const [saving, setSaving] = useState(false);
  const [message, setMessage] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    let cancelled = false;
    Promise.all([getSettings(), getActiveContext()])
      .then(([nextSettings, nextContext]) => {
        if (!cancelled) {
          setSettings(nextSettings);
          setContext(nextContext);
        }
      })
      .catch((caught: unknown) => {
        if (!cancelled) {
          setError(asApiError(caught).message);
        }
      })
      .finally(() => {
        if (!cancelled) {
          setLoading(false);
        }
      });
    return () => {
      cancelled = true;
    };
  }, []);

  async function openPanel(tab: "summary" | "settings") {
    setError(null);
    try {
      const [active] = await chrome.tabs.query({ active: true, currentWindow: true });
      if (!active) {
        setError("No active tab is available.");
        return;
      }
      await openSidePanel(active, tab);
      window.close();
    } catch (caught) {
      setError(asApiError(caught).message);
    }
  }

  async function save() {
    const detected = context?.detected;
    if (!detected) return;
    setSaving(true);
    setMessage(null);
    setError(null);
    try {
      const outcome = await saveDetected(detected);
      if (!outcome.ok) {
        setError(outcome.error?.message ?? "The paper could not be saved.");
        return;
      }
      setMessage("Saved. Retrievable from your library and MCP tools.");
    } catch (caught) {
      setError(asApiError(caught).message);
    } finally {
      setSaving(false);
    }
  }

  const detected = context?.detected;
  const supported = detected?.supported === true;
  const title = detected?.title ?? detected?.pageTitle ?? "No paper detected";
  const callNumber = detected?.arxivId
    ? `arXiv:${detected.arxivId}`
    : detected?.doi
      ? `doi:${detected.doi}`
      : "Exact-title match";
  const accessLabel = detected?.pdfUrl
    ? "Open PDF detected"
    : detected?.source
      ? humanize(detected.source)
      : "Metadata";

  return (
    <div className="popup">
      <header className="popup__header">
        <div className="ext-brand">
          <span className="ext-brand__wordmark">ResearchBridge</span>
          <span className="ext-brand__sub">Catalogue card</span>
        </div>
        <span className={`badge ${settings?.hasToken ? "badge--success" : "badge--warning"}`}>
          {settings?.hasToken ? "Token set" : "No token"}
        </span>
      </header>

      {loading ? <LoadingState label="Detecting page…" compact /> : null}

      {!loading && error ? <InlineNotice tone="danger">{error}</InlineNotice> : null}

      {!loading && !supported ? (
        <div className="popup__card">
          <p className="popup__title">Unsupported page</p>
          <p className="hint" style={{ margin: 0 }}>
            {detected?.reason ??
              context?.error ??
              "No arXiv id, DOI or citation metadata found. Nothing was sent to the API."}
          </p>
          <div className="popup__actions">
            <button
              type="button"
              className="button button--secondary"
              onClick={() => void openPanel("summary")}
            >
              Open side panel
            </button>
            <button
              type="button"
              className="button button--ghost"
              onClick={() => void openPanel("settings")}
            >
              Settings
            </button>
          </div>
        </div>
      ) : null}

      {!loading && supported ? (
        <article className="popup__card">
          <div className="popup__meta-row">
            <span className="popup__access">{accessLabel}</span>
            <span className="popup__callnum">{callNumber}</span>
          </div>
          <h2 className="popup__title">{title}</h2>
          {detected?.authors && detected.authors.length > 0 ? (
            <p className="hint" style={{ margin: 0 }}>
              {formatAuthors(detected.authors)}
              {detected?.year ? ` · ${detected.year}` : ""}
            </p>
          ) : detected?.year ? (
            <p className="hint" style={{ margin: 0 }}>
              {detected.year}
            </p>
          ) : null}

          {!settings?.hasToken ? (
            <InlineNotice tone="warning">
              Add your API token in Settings before saving.
            </InlineNotice>
          ) : null}

          {message ? <InlineNotice tone="success">{message}</InlineNotice> : null}

          <div className="popup__actions">
            <button
              type="button"
              className="button button--primary"
              onClick={() => void save()}
              disabled={saving || !settings?.hasToken}
            >
              {saving ? "Saving…" : "Save to library"}
            </button>
            <button
              type="button"
              className="button button--secondary"
              onClick={() => void openPanel("summary")}
            >
              Open side panel
            </button>
            <button
              type="button"
              className="button button--ghost"
              onClick={() => void openPanel("settings")}
            >
              Settings
            </button>
          </div>
          <p className="hint" style={{ margin: 0 }}>
            Detection is local. The URL is sent only when you click Save or Open.
          </p>
        </article>
      ) : null}
    </div>
  );
}
