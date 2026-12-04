import { useEffect, useState } from "react";
import type { ActiveContextResult, SettingsInfo } from "../shared/protocol";
import { openSidePanel } from "../shared/messaging";
import { formatAuthors } from "../../../shared/lib/format";
import {
  asApiError,
  getActiveContext,
  getSettings,
  saveDetected,
} from "../sidepanel/api";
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
    if (!detected) {
      return;
    }
    setSaving(true);
    setMessage(null);
    setError(null);
    try {
      const outcome = await saveDetected(detected);
      if (!outcome.ok) {
        setError(outcome.error?.message ?? "The paper could not be saved.");
        return;
      }
      setMessage("Saved. The MCP server can retrieve it from your library now.");
    } catch (caught) {
      setError(asApiError(caught).message);
    } finally {
      setSaving(false);
    }
  }

  const detected = context?.detected;
  const supported = detected?.supported === true;
  const title = detected?.title ?? detected?.pageTitle ?? "No paper detected";

  return (
    <div className="popup">
      <header className="popup__header">
        <div className="ext-brand">
          <span className="ext-brand__mark" aria-hidden="true">
            RB
          </span>
          <div>
            <strong>ResearchBridge</strong>
            <span className="ext-brand__sub">Evidence-first reading</span>
          </div>
        </div>
        <span className={`badge ${settings?.hasToken ? "badge--success" : "badge--warning"}`}>
          {settings?.hasToken ? "Token set" : "No token"}
        </span>
      </header>

      {loading ? <LoadingState label="Detecting the page…" compact /> : null}

      {!loading && error ? <InlineNotice tone="danger">{error}</InlineNotice> : null}

      {!loading && !supported ? (
        <div className="popup__body">
          <p className="popup__title">Unsupported page</p>
          <p className="hint">
            {detected?.reason ??
              context?.error ??
              "This page has no arXiv id, DOI or citation metadata. Nothing was sent to the API."}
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
        <div className="popup__body">
          <p className="popup__eyebrow">
            {detected?.arxivId
              ? `arXiv:${detected.arxivId}`
              : detected?.doi
                ? `DOI:${detected.doi}`
                : "Exact-title match"}
          </p>
          <p className="popup__title">{title}</p>
          {detected?.authors && detected.authors.length > 0 ? (
            <p className="hint">{formatAuthors(detected.authors)}</p>
          ) : null}
          {detected?.year ? <p className="hint">{detected.year}</p> : null}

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
          <p className="hint">
            Detection is local. The page URL is sent only after you click Save or another action.
          </p>
        </div>
      ) : null}
    </div>
  );
}
