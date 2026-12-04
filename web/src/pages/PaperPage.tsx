import { useState } from "react";
import { Link, useParams } from "react-router-dom";
import {
  ApiError,
  asApiError,
  getPaper,
  saveToLibrary,
} from "../api/client";
import type { PaperOut, SourceRef, WarningMessage } from "../api/types";
import {
  AccessBadge,
  Badge,
  SourceBadge,
} from "../components/Badge";
import { Tabs, type TabDefinition } from "../components/Tabs";
import {
  ErrorState,
  InlineNotice,
  LoadingState,
} from "../components/States";
import { WarningList } from "../components/WarningList";
import { useCompare } from "../compare/CompareContext";
import { useAsync } from "../hooks/useAsync";
import { formatAuthors, humanize } from "../lib/format";
import { AskTab } from "./paper/AskTab";
import { CitationsTab } from "./paper/CitationsTab";
import { CodeTab } from "./paper/CodeTab";
import { ExtractionPanel } from "./paper/ExtractionPanel";
import { FutureScopeTab } from "./paper/FutureScopeTab";
import { SummaryTab } from "./paper/SummaryTab";

const TABS: TabDefinition[] = [
  { id: "summary", label: "Summary" },
  { id: "methodology", label: "Methodology" },
  { id: "results", label: "Results" },
  { id: "future-scope", label: "Future scope" },
  { id: "ask", label: "Ask" },
  { id: "citations", label: "Citations" },
  { id: "code", label: "Code" },
];

type SaveState = "idle" | "saving" | "saved" | "error";

function PaperView({
  paper,
  sources,
  warnings,
}: {
  paper: PaperOut;
  sources: SourceRef[];
  warnings: WarningMessage[];
}) {
  const [activeTab, setActiveTab] = useState("summary");
  const [saveState, setSaveState] = useState<SaveState>("idle");
  const [saveError, setSaveError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);
  const compare = useCompare();
  const inCompare = compare.has(paper.id);

  const externalLinks = new Map<string, string>();
  if (paper.url) {
    externalLinks.set(paper.url, "Publisher page");
  }
  if (paper.pdf_url) {
    externalLinks.set(paper.pdf_url, "PDF");
  }
  if (paper.doi) {
    externalLinks.set(`https://doi.org/${paper.doi}`, "DOI");
  }
  if (paper.arxiv_id) {
    externalLinks.set(`https://arxiv.org/abs/${paper.arxiv_id}`, "arXiv");
  }

  async function handleSave() {
    setSaveState("saving");
    setSaveError(null);
    try {
      await saveToLibrary(paper.id, "paper");
      setSaveState("saved");
    } catch (caught) {
      setSaveState("error");
      setSaveError(asApiError(caught).message);
    }
  }

  function handleCompare() {
    const outcome = compare.toggle({
      paper_id: paper.id,
      title: paper.title,
      year: paper.year,
    });
    if (outcome === "full") {
      setNotice(`Compare supports up to ${compare.max} papers. Remove one before adding another.`);
    } else {
      setNotice(null);
    }
  }

  return (
    <div className="page paper-page">
      <Link to="/search" className="back-link">
        ← Back to search
      </Link>

      <header className="paper-header">
        <div className="paper-header__main">
          <div className="badge-row">
            <SourceBadge source={paper.source} />
            <AccessBadge status={paper.access_status} />
            {paper.license ? <Badge tone="neutral">{humanize(paper.license)}</Badge> : null}
          </div>
          <h1>{paper.title}</h1>
          <p className="paper-header__authors">{formatAuthors(paper.authors)}</p>
          <p className="paper-header__meta">
            {[paper.year, paper.venue].filter(Boolean).join(" · ") || "Year and venue not reported"}
          </p>
          {externalLinks.size > 0 ? (
            <div className="paper-header__links">
              {Array.from(externalLinks.entries()).map(([href, label]) => (
                <a key={href} href={href} target="_blank" rel="noreferrer noopener">
                  {label} ↗
                </a>
              ))}
            </div>
          ) : null}
        </div>

        <div className="paper-header__actions">
          <button
            type="button"
            className="button button--primary"
            onClick={() => void handleSave()}
            disabled={saveState === "saving" || saveState === "saved"}
          >
            {saveState === "saving"
              ? "Saving…"
              : saveState === "saved"
                ? "Saved to library ✓"
                : "Save to library"}
          </button>
          <button
            type="button"
            className={`button button--secondary${inCompare ? " is-active" : ""}`}
            aria-pressed={inCompare}
            onClick={handleCompare}
          >
            {inCompare ? "In compare" : "Add to compare"}
          </button>
        </div>
      </header>

      {warnings.length ? <WarningList warnings={warnings} /> : null}

      {paper.access_status === "abstract_only" ? (
        <InlineNotice tone="warning">
          Only the abstract is available for this paper. Full-text extraction may return{" "}
          <strong>Not reported</strong>. If you have the PDF, upload it from the Library to index
          the full text.
        </InlineNotice>
      ) : null}

      {saveState === "error" && saveError ? (
        <InlineNotice tone="danger">{saveError}</InlineNotice>
      ) : null}

      {notice ? <InlineNotice tone="warning">{notice}</InlineNotice> : null}

      {paper.abstract ? (
        <details className="abstract">
          <summary>Abstract</summary>
          <p>{paper.abstract}</p>
        </details>
      ) : null}

      <Tabs tabs={TABS} active={activeTab} onChange={setActiveTab} label="Paper views" />

      <div
        className="tab-panel"
        role="tabpanel"
        id={`panel-${activeTab}`}
        aria-labelledby={`tab-${activeTab}`}
        tabIndex={0}
      >
        {activeTab === "summary" ? <SummaryTab paper={paper} sources={sources} /> : null}
        {activeTab === "methodology" ? (
          <ExtractionPanel paper={paper} sources={sources} kind="methodology" />
        ) : null}
        {activeTab === "results" ? (
          <ExtractionPanel paper={paper} sources={sources} kind="results" />
        ) : null}
        {activeTab === "future-scope" ? <FutureScopeTab paper={paper} sources={sources} /> : null}
        {activeTab === "ask" ? <AskTab paper={paper} sources={sources} /> : null}
        {activeTab === "citations" ? <CitationsTab paper={paper} /> : null}
        {activeTab === "code" ? <CodeTab paper={paper} /> : null}
      </div>
    </div>
  );
}

export function PaperPage() {
  const { id } = useParams<{ id: string }>();
  const state = useAsync(
    async (signal) => {
      const { envelope } = await getPaper(id ?? "", signal);
      if (!envelope.data) {
        throw new ApiError("Paper not found.", { code: "NOT_FOUND" });
      }
      return {
        paper: envelope.data,
        sources: envelope.sources,
        warnings: envelope.warnings,
      };
    },
    [id],
    { enabled: Boolean(id) },
  );

  if (!id) {
    return <ErrorState error={new ApiError("No paper id was provided.", { code: "INVALID_INPUT" })} />;
  }

  if (state.loading) {
    return <LoadingState label="Loading the paper…" />;
  }

  if (state.error) {
    return (
      <ErrorState
        error={state.error}
        title="This paper could not be loaded"
        onRetry={state.reload}
      />
    );
  }

  if (!state.data) {
    return <ErrorState error={new ApiError("Paper not found.", { code: "NOT_FOUND" })} />;
  }

  return (
    <PaperView
      paper={state.data.paper}
      sources={state.data.sources}
      warnings={state.data.warnings}
    />
  );
}
