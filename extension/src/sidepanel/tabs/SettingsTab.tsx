import { useEffect, useState, type FormEvent } from "react";
import type { SettingsInfo } from "../../shared/protocol";
import { DEFAULT_BASE_URL } from "../../shared/protocol";
import {
  asApiError,
  clearToken,
  saveSettings,
  testConnection,
} from "../api";
import { InlineNotice } from "../components/States";
import { ensureOriginPermission } from "../lib/permissions";

function validBaseUrl(value: string): boolean {
  try {
    const url = new URL(value);
    return url.protocol === "http:" || url.protocol === "https:";
  } catch {
    return false;
  }
}

export function SettingsTab({
  settings,
  onSaved,
}: {
  settings: SettingsInfo | null;
  onSaved: (settings: SettingsInfo) => void;
}) {
  const [token, setToken] = useState("");
  const [baseUrl, setBaseUrl] = useState(settings?.baseUrl ?? DEFAULT_BASE_URL);
  const [showToken, setShowToken] = useState(false);
  const [saving, setSaving] = useState(false);
  const [testing, setTesting] = useState(false);
  const [status, setStatus] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    if (settings) {
      setBaseUrl(settings.baseUrl);
    }
  }, [settings]);

  async function persist(includeToken: boolean): Promise<SettingsInfo | null> {
    const clean = (baseUrl.trim() || DEFAULT_BASE_URL).replace(/\/+$/, "");
    if (!validBaseUrl(clean)) {
      setError("Enter a valid http:// or https:// API base URL.");
      return null;
    }

    const granted = await ensureOriginPermission(clean);
    if (!granted) {
      setError(
        "Chrome did not grant access to that API origin. Approve the permission prompt or use localhost.",
      );
      return null;
    }

    const result = await saveSettings({
      baseUrl: clean,
      token: includeToken && token.trim() ? token.trim() : undefined,
    });
    if (!result.ok || !result.settings) {
      setError(result.error?.message ?? "The settings could not be saved.");
      return null;
    }
    setToken("");
    setBaseUrl(result.settings.baseUrl);
    onSaved(result.settings);
    return result.settings;
  }

  async function handleSave(event?: FormEvent<HTMLFormElement>) {
    event?.preventDefault();
    setSaving(true);
    setStatus(null);
    setError(null);
    try {
      const saved = await persist(true);
      if (saved) {
        setStatus("Settings saved in chrome.storage.local.");
      }
    } catch (caught) {
      setError(asApiError(caught).message);
    } finally {
      setSaving(false);
    }
  }

  async function handleTest() {
    setSaving(true);
    setTesting(true);
    setStatus(null);
    setError(null);
    try {
      const saved = await persist(true);
      if (!saved) {
        return;
      }
      const result = await testConnection();
      if (result.ok) {
        setStatus(result.message);
      } else {
        setError(result.message);
      }
    } catch (caught) {
      setError(asApiError(caught).message);
    } finally {
      setSaving(false);
      setTesting(false);
    }
  }

  async function handleClear() {
    try {
      const next = await clearToken();
      setToken("");
      onSaved(next);
      setStatus("API token removed from chrome.storage.local.");
      setError(null);
    } catch (caught) {
      setError(asApiError(caught).message);
    }
  }

  return (
    <div className="settings-page">
      <p className="hint">
        The token stays in <code>chrome.storage.local</code> and is sent only to the API origin
        you configure. It is never placed in page context.
      </p>

      {status ? <InlineNotice tone="success">{status}</InlineNotice> : null}
      {error ? <InlineNotice tone="danger">{error}</InlineNotice> : null}

      <section className="card settings-card" aria-labelledby="ext-connection-heading">
        <div className="section-heading">
          <h2 id="ext-connection-heading">API connection</h2>
          <span className={`badge ${settings?.hasToken ? "badge--success" : "badge--warning"}`}>
            {settings?.hasToken ? "Token configured" : "No token"}
          </span>
        </div>

        <form onSubmit={handleSave} className="form-grid">
          <div className="field field--full">
            <label htmlFor="ext-base-url">API base URL</label>
            <input
              id="ext-base-url"
              type="url"
              value={baseUrl}
              onChange={(event) => setBaseUrl(event.target.value)}
              placeholder={DEFAULT_BASE_URL}
              spellCheck={false}
              autoComplete="url"
            />
            <p className="hint">
              Defaults to <code>{DEFAULT_BASE_URL}</code>. A custom HTTPS origin asks for
              permission for that origin only when you save.
            </p>
          </div>

          <div className="field field--full">
            <label htmlFor="ext-token">API token</label>
            <div className="token-input">
              <input
                id="ext-token"
                type={showToken ? "text" : "password"}
                value={token}
                onChange={(event) => setToken(event.target.value)}
                placeholder={
                  settings?.hasToken
                    ? "Leave blank to keep the current token"
                    : "Paste the token printed by seed_demo"
                }
                spellCheck={false}
                autoComplete="off"
              />
              <button
                type="button"
                className="button button--ghost button--small"
                onClick={() => setShowToken((current) => !current)}
                aria-pressed={showToken}
              >
                {showToken ? "Hide" : "Show"}
              </button>
            </div>
            <p className="hint">
              Only a hash of the token is stored on the server. Do not use a shared browser
              profile with a production token.
            </p>
          </div>

          <div className="field--full form-actions">
            <button className="button button--primary" type="submit" disabled={saving || testing}>
              Save settings
            </button>
            <button
              className="button button--secondary"
              type="button"
              onClick={() => void handleTest()}
              disabled={testing}
            >
              {testing ? "Testing…" : "Save and test connection"}
            </button>
            <button
              className="button button--ghost"
              type="button"
              onClick={() => void handleClear()}
              disabled={!settings?.hasToken && !token}
            >
              Clear token
            </button>
          </div>
        </form>
      </section>

      <section className="card settings-help" aria-labelledby="ext-token-help-heading">
        <h2 id="ext-token-help-heading">Getting a token</h2>
        <p>Create a local demo user and token from the repository root:</p>
        <pre className="code-block">
          <code>.\.venv\Scripts\python -m app.scripts.seed_demo</code>
        </pre>
        <p className="hint">
          The plaintext token is printed once. The MCP server reads the same token from
          <code> RESEARCHBRIDGE_API_TOKEN</code>.
        </p>
        <p>
          API reference:{" "}
          <a href={`${baseUrl || DEFAULT_BASE_URL}/docs`} target="_blank" rel="noreferrer noopener">
            {baseUrl || DEFAULT_BASE_URL}/docs ↗
          </a>
        </p>
      </section>
    </div>
  );
}
