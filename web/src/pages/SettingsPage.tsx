import { useState, type FormEvent } from "react";
import {
  asApiError,
  DEFAULT_BASE_URL,
  getLibrary,
} from "../api/client";
import { InlineNotice } from "../components/States";
import { useSettings } from "../settings/SettingsContext";

function validBaseUrl(value: string): boolean {
  try {
    const url = new URL(value);
    return url.protocol === "http:" || url.protocol === "https:";
  } catch {
    return false;
  }
}

export function SettingsPage() {
  const settings = useSettings();
  const [token, setToken] = useState(settings.token);
  const [baseUrl, setBaseUrl] = useState(settings.baseUrl);
  const [showToken, setShowToken] = useState(false);
  const [saving, setSaving] = useState(false);
  const [testing, setTesting] = useState(false);
  const [status, setStatus] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  function prepareValues(): { token: string; baseUrl: string } | null {
    const cleanBase = (baseUrl.trim() || DEFAULT_BASE_URL).replace(/\/+$/, "");
    if (!validBaseUrl(cleanBase)) {
      setError("Enter a valid http:// or https:// API base URL.");
      return null;
    }
    return { token: token.trim(), baseUrl: cleanBase };
  }

  function handleSave(event?: FormEvent<HTMLFormElement>) {
    event?.preventDefault();
    const values = prepareValues();
    if (!values) {
      return;
    }
    settings.update(values);
    setBaseUrl(values.baseUrl);
    setError(null);
    setStatus("Settings saved in this browser.");
  }

  async function handleTest() {
    const values = prepareValues();
    if (!values) {
      return;
    }
    settings.update(values);
    setBaseUrl(values.baseUrl);
    setSaving(true);
    setTesting(true);
    setStatus(null);
    setError(null);
    try {
      const { envelope } = await getLibrary();
      const count = envelope.data?.items.length ?? 0;
      setStatus(
        `Connected to ${values.baseUrl}. The library returned ${count} saved ${
          count === 1 ? "paper" : "papers"
        }.`,
      );
    } catch (caught) {
      setError(asApiError(caught).message);
    } finally {
      setSaving(false);
      setTesting(false);
    }
  }

  function handleClear() {
    settings.clearToken();
    setToken("");
    setError(null);
    setStatus("API token removed from this browser.");
  }

  return (
    <div className="page settings-page">
      <header className="page-header">
        <div>
          <p className="eyebrow">Configure</p>
          <h1>Settings</h1>
          <p className="page-header__lede">
            Connect this browser to your ResearchBridge API. The token stays in this browser and is
            sent only to the API origin you configure.
          </p>
        </div>
      </header>

      {status ? <InlineNotice tone="success">{status}</InlineNotice> : null}
      {error ? <InlineNotice tone="danger">{error}</InlineNotice> : null}

      <section className="card settings-card" aria-labelledby="connection-heading">
        <div className="section-heading">
          <h2 id="connection-heading">API connection</h2>
          <span className={`badge ${settings.hasToken ? "badge--success" : "badge--warning"}`}>
            {settings.hasToken ? "Token configured" : "No token"}
          </span>
        </div>

        <form onSubmit={handleSave} className="form-grid">
          <div className="field field--full">
            <label htmlFor="settings-base-url">API base URL</label>
            <input
              id="settings-base-url"
              type="url"
              value={baseUrl}
              onChange={(event) => setBaseUrl(event.target.value)}
              placeholder={DEFAULT_BASE_URL}
              spellCheck={false}
              autoComplete="url"
            />
            <p className="hint">
              Defaults to <code>{DEFAULT_BASE_URL}</code>. In production, use your HTTPS API
              origin.
            </p>
          </div>

          <div className="field field--full">
            <label htmlFor="settings-token">API token</label>
            <div className="token-input">
              <input
                id="settings-token"
                type={showToken ? "text" : "password"}
                value={token}
                onChange={(event) => setToken(event.target.value)}
                placeholder="Paste the token printed by seed_demo"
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
              The token is stored in this browser&apos;s local storage and sent as a Bearer token
              to the API base URL. Do not use a shared browser profile with a production token.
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
              onClick={handleClear}
              disabled={!settings.hasToken && !token}
            >
              Clear token
            </button>
          </div>
        </form>
      </section>

      <section className="card settings-help" aria-labelledby="token-help-heading">
        <h2 id="token-help-heading">Getting a token</h2>
        <p>
          Create a local demo user and token from the repository root:
        </p>
        <pre className="code-block">
          <code>.\.venv\Scripts\python -m app.scripts.seed_demo</code>
        </pre>
        <p className="hint">
          Run it from <code>backend/</code> or with the backend package on the Python path. Only a
          hash of the token is stored in the database; the plaintext is printed once.
        </p>
        <p>
          The REST API reference is available at{" "}
          <a href={`${settings.baseUrl}/docs`} target="_blank" rel="noreferrer noopener">
            {settings.baseUrl}/docs ↗
          </a>
          .
        </p>
      </section>
    </div>
  );
}
