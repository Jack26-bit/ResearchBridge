import { Command, Moon, Sun } from "@phosphor-icons/react";
import { useState, type ReactNode } from "react";
import { Link, NavLink, useLocation, useNavigate } from "react-router-dom";
import { useCompare } from "../compare/CompareContext";
import { useSettings } from "../settings/SettingsContext";
import { Button } from "./ui/Button";
import { CommandBar } from "./ui/CommandBar";

function navClass({ isActive }: { isActive: boolean }): string {
  return `rb-nav__link${isActive ? " rb-nav__link--active" : ""}`;
}

export function AppShell({ children }: { children: ReactNode }) {
  const { theme, setTheme } = useSettings();
  const { items, max, clear } = useCompare();
  const location = useLocation();
  const navigate = useNavigate();
  const [cmdOpen, setCmdOpen] = useState(false);

  const showTray = items.length > 0 && !location.pathname.startsWith("/compare");

  return (
    <div className="rb-shell">
      <a className="rb-skip-link" href="#main">
        Skip to content
      </a>

      <header className="rb-topbar">
        <div className="rb-topbar__inner">
          <Link to="/" className="rb-wordmark">
            ResearchBridge
          </Link>

          <nav className="rb-nav" aria-label="Main navigation">
            <NavLink to="/search" className={navClass}>
              Search
            </NavLink>
            <NavLink to="/library" className={navClass}>
              Library
            </NavLink>
            <NavLink to="/compare" className={navClass}>
              Compare{items.length > 0 ? ` (${items.length})` : ""}
            </NavLink>
            <NavLink to="/project" className={navClass}>
              Project
            </NavLink>
            <NavLink to="/connect" className={navClass}>
              Connect
            </NavLink>
            <NavLink to="/settings" className={navClass}>
              Settings
            </NavLink>
          </nav>

          <div className="rb-row">
            <Button
              variant="quiet"
              size="sm"
              aria-label={theme === "dark" ? "Switch to Vellum light theme" : "Switch to Reading Room dark theme"}
              onClick={() => setTheme(theme === "dark" ? "light" : "dark")}
            >
              {theme === "dark" ? (
                <Sun size={18} weight="light" aria-hidden="true" />
              ) : (
                <Moon size={18} weight="light" aria-hidden="true" />
              )}
            </Button>
            <Button
              variant="secondary"
              size="sm"
              aria-label="Open command bar"
              onClick={() => setCmdOpen(true)}
            >
              <Command size={16} weight="light" aria-hidden="true" />
              <span className="rb-mono" style={{ fontSize: 11 }}>
                Ctrl K
              </span>
            </Button>
          </div>
        </div>
      </header>

      <main id="main" className="rb-main">
        {children}
      </main>

      {showTray ? (
        <aside
          aria-label="Compare selection"
          style={{
            position: "sticky",
            bottom: 16,
            margin: "0 auto 16px",
            padding: "10px 16px",
            background: "var(--surface-raised)",
            border: "1px solid var(--rule-strong)",
            borderRadius: "var(--radius)",
            boxShadow: "var(--shadow-overlay)",
            display: "flex",
            alignItems: "center",
            gap: 12,
          }}
        >
          <span className="rb-mono" style={{ fontSize: 12 }}>
            {items.length}/{max} selected
          </span>
          <Button variant="primary" size="sm" onClick={() => navigate("/compare")}>
            Compare
          </Button>
          <Button variant="quiet" size="sm" onClick={clear}>
            Clear
          </Button>
        </aside>
      ) : null}

      <footer className="rb-footer">
        <div className="rb-footer__inner">
          <span>ResearchBridge · Team 31, REVA University</span>
          <span>Evidence-first research intelligence for AI coding agents</span>
        </div>
      </footer>

      <CommandBar
        open={cmdOpen}
        onOpenChange={setCmdOpen}
        items={[
          { id: "home", label: "Home", hint: "/", onSelect: () => navigate("/") },
          { id: "search", label: "Search papers", hint: "/search", onSelect: () => navigate("/search") },
          { id: "library", label: "Open library", hint: "/library", onSelect: () => navigate("/library") },
          { id: "compare", label: "Compare selected papers", hint: "/compare", onSelect: () => navigate("/compare") },
          { id: "project", label: "Project analysis & suggestions", hint: "/project", onSelect: () => navigate("/project") },
          { id: "gaps", label: "Research gaps", hint: "/research-gaps", onSelect: () => navigate("/research-gaps") },
          { id: "connect", label: "Connect MCP agent", hint: "/connect", onSelect: () => navigate("/connect") },
          { id: "settings", label: "Settings", hint: "/settings", onSelect: () => navigate("/settings") },
          ...(import.meta.env.DEV
            ? [{ id: "styleguide", label: "Living Style Guide", hint: "/styleguide", onSelect: () => navigate("/styleguide") }]
            : []),
        ]}
      />
    </div>
  );
}
