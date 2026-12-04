import type { ReactNode } from "react";
import { Link, NavLink, useLocation } from "react-router-dom";
import { useCompare } from "../compare/CompareContext";
import { useSettings } from "../settings/SettingsContext";

function BrandMark() {
  return (
    <svg
      className="brand__mark"
      viewBox="0 0 32 32"
      width="30"
      height="30"
      aria-hidden="true"
      focusable="false"
    >
      <rect x="1" y="1" width="30" height="30" rx="9" fill="currentColor" opacity="0.12" />
      <path
        d="M5.5 22.5c3.8-8.8 17.2-8.8 21 0"
        fill="none"
        stroke="currentColor"
        strokeWidth="2.4"
        strokeLinecap="round"
      />
      <path
        d="M8.5 22.5v-5M16 22.5v-9M23.5 22.5v-5"
        fill="none"
        stroke="currentColor"
        strokeWidth="2.2"
        strokeLinecap="round"
      />
      <path
        d="M4 22.5h24"
        fill="none"
        stroke="currentColor"
        strokeWidth="2.2"
        strokeLinecap="round"
      />
    </svg>
  );
}

function navClass({ isActive }: { isActive: boolean }): string {
  return `nav__link${isActive ? " nav__link--active" : ""}`;
}

function CompareTray() {
  const { items, max, clear } = useCompare();
  const location = useLocation();

  if (items.length === 0 || location.pathname.startsWith("/compare")) {
    return null;
  }

  return (
    <aside className="compare-tray" aria-label="Compare selection">
      <div className="compare-tray__text">
        <strong>{items.length}</strong> of {max} papers selected
        <span className="compare-tray__titles">{items.map((item) => item.title).join(" · ")}</span>
      </div>
      <div className="compare-tray__actions">
        <Link className="button button--primary button--small" to="/compare">
          Compare
        </Link>
        <button type="button" className="button button--ghost button--small" onClick={clear}>
          Clear
        </button>
      </div>
    </aside>
  );
}

export function AppShell({ children }: { children: ReactNode }) {
  const { hasToken } = useSettings();
  const { items } = useCompare();

  return (
    <div className="app">
      <a className="skip-link" href="#main">
        Skip to content
      </a>

      <header className="app-header">
        <div className="app-header__inner">
          <Link to="/search" className="brand" aria-label="ResearchBridge home">
            <BrandMark />
            <span className="brand__text">
              <span className="brand__name">ResearchBridge</span>
              <span className="brand__tagline">Evidence-first research</span>
            </span>
          </Link>

          <nav className="nav" aria-label="Main navigation">
            <NavLink to="/search" className={navClass}>
              Search
            </NavLink>
            <NavLink to="/compare" className={navClass}>
              Compare
              {items.length > 0 ? <span className="nav__count">{items.length}</span> : null}
            </NavLink>
            <NavLink to="/library" className={navClass}>
              Library
            </NavLink>
            <NavLink to="/settings" className={navClass}>
              Settings
            </NavLink>
          </nav>

          <Link
            to="/settings"
            className={`token-pill${hasToken ? " token-pill--ready" : " token-pill--missing"}`}
            title={hasToken ? "An API token is configured in this browser" : "Add an API token"}
          >
            <span className="token-pill__dot" aria-hidden="true" />
            {hasToken ? "Token set" : "Add token"}
          </Link>
        </div>
      </header>

      <main id="main" className="app-main" tabIndex={-1}>
        {children}
      </main>

      <CompareTray />

      <footer className="app-footer">
        <span>ResearchBridge</span>
        <span>Claims stay linked to their evidence.</span>
      </footer>
    </div>
  );
}
