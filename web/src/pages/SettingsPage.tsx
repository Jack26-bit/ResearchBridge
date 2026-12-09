import { Eye, EyeSlash } from "@phosphor-icons/react";
import { useState, type FormEvent } from "react";
import { asApiError, DEFAULT_BASE_URL, getLibrary } from "../api/client";
import { Badge } from "../components/Badge";
import { Button } from "../components/ui/Button";
import { Input, Select } from "../components/ui/Input";
import { WarningNote } from "../components/ui/WarningNote";
import { useSettings, type ThemeMode } from "../settings/SettingsContext";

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
    <div className="rb-stack rb-stack--lg" style={{ maxWidth: 680 }}>
      <header style={{ borderBottom: "1px solid var(--rule)", paddingBottom: 16 }}>
        <div className="rb-small-caps muted">Configure</div>
        <h1 className="rb-display" style={{ fontSize: "clamp(2rem, 3.5vw, 2.75rem)" }}>
          Settings
        </h1>
        <p className="rb-reading muted" style={{ margin: "8px 0 0" }}>
          Connect this browser to your ResearchBridge API and set reading-room preferences.
        </p>
      </header>

      {status ? <WarningNote code="OK">{status}</WarningNote> : null}
      {error ? (
        <WarningNote code="ERROR" tone="danger">
          {error}
        </WarningNote>
      ) : null}

      <section
        aria-labelledby="connection-heading"
        style={{
          background: "var(--surface)",
          border: "1px solid var(--rule)",
          borderRadius: "var(--radius-paper)",
          padding: 24,
        }}
      >
        <div className="rb-row" style={{ justifyContent: "space-between", marginBottom: 16 }}>
          <h2 id="connection-heading" style={{ fontFamily: "var(--font-reading)", margin: 0 }}>
            API connection
          </h2>
          <Badge tone={settings.hasToken ? "success" : "warning"}>
            {settings.hasToken ? "Token configured" : "No token"}
          </Badge>
        </div>

        <form onSubmit={handleSave} className="rb-stack">
          <div>
            <label htmlFor="settings-base-url" className="rb-small-caps" style={{ display: "block", marginBottom: 6 }}>
              API base URL
            </label>
            <Input
              id="settings-base-url"
              type="url"
              value={baseUrl}
              onChange={(event) => setBaseUrl(event.target.value)}
              placeholder={DEFAULT_BASE_URL}
              spellCheck={false}
              autoComplete="url"
            />
          </div>

          <div>
            <label htmlFor="settings-token" className="rb-small-caps" style={{ display: "block", marginBottom: 6 }}>
              Bearer API token
            </label>
            <div className="rb-row">
              <div style={{ flex: 1 }}>
                <Input
                  id="settings-token"
                  type={showToken ? "text" : "password"}
                  value={token}
                  onChange={(event) => setToken(event.target.value)}
                  placeholder="Paste the token printed by seed_demo"
                  spellCheck={false}
                  autoComplete="off"
                />
              </div>
              <Button
                variant="secondary"
                size="sm"
                onClick={() => setShowToken((c) => !c)}
                aria-pressed={showToken}
                aria-label={showToken ? "Hide token" : "Show token"}
              >
                {showToken ? (
                  <>
                    <EyeSlash size={16} weight="light" aria-hidden="true" /> Hide
                  </>
                ) : (
                  <>
                    <Eye size={16} weight="light" aria-hidden="true" /> Show
                  </>
                )}
              </Button>
            </div>
            <p className="muted" style={{ fontSize: 12.5, margin: "6px 0 0" }}>
              Stored in localStorage and sent only to the configured API origin.
            </p>
          </div>

          <div className="rb-row">
            <Button variant="primary" type="submit" disabled={testing}>
              Save settings
            </Button>
            <Button variant="secondary" onClick={() => void handleTest()} disabled={testing}>
              {testing ? "Testing…" : "Test connection"}
            </Button>
            <Button variant="quiet" onClick={handleClear} disabled={!settings.hasToken && !token}>
              Clear token
            </Button>
          </div>
        </form>
      </section>

      <section
        aria-labelledby="appearance-heading"
        style={{
          background: "var(--surface)",
          border: "1px solid var(--rule)",
          borderRadius: "var(--radius-paper)",
          padding: 24,
        }}
      >
        <h2 id="appearance-heading" style={{ fontFamily: "var(--font-reading)", margin: "0 0 16px" }}>
          Reading room appearance
        </h2>
        <div className="rb-stack">
          <div style={{ maxWidth: 280 }}>
            <label className="rb-small-caps" style={{ display: "block", marginBottom: 6 }}>
              Theme
            </label>
            <Select
              value={settings.theme}
              onValueChange={(v) => settings.setTheme(v as ThemeMode)}
              ariaLabel="Theme"
              options={[
                { value: "light", label: "Vellum (light)" },
                { value: "dark", label: "Reading Room (dark)" },
                { value: "system", label: "Follow system" },
              ]}
            />
          </div>

          <label className="rb-row" style={{ cursor: "pointer" }}>
            <input
              type="checkbox"
              checked={settings.reducedMotion}
              onChange={(e) => settings.setReducedMotion(e.target.checked)}
            />
            <span style={{ fontSize: 14 }}>
              Reduce motion & disable paper grain texture
            </span>
          </label>
        </div>
      </section>
    </div>
  );
}
