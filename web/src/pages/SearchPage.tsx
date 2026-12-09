import { useState, type FormEvent } from "react";
import { Link, useSearchParams } from "react-router-dom";
import { ApiError, asApiError, saveToLibrary, searchPapers } from "../api/client";
import type { SearchResult, WarningMessage } from "../api/types";
import { useCompare } from "../compare/CompareContext";
import { SourceBadge } from "../components/Badge";
import { Button } from "../components/ui/Button";
import { EmptyState } from "../components/ui/EmptyState";
import { Input } from "../components/ui/Input";
import { Skeleton } from "../components/ui/Skeleton";
import { WarningNote } from "../components/ui/WarningNote";
import { formatAuthors, pluralize } from "../lib/format";

const ALL_SOURCES = [
  { id: "arxiv", label: "arXiv" },
  { id: "openalex", label: "OpenAlex" },
  { id: "semanticscholar", label: "Semantic Scholar" },
  { id: "crossref", label: "Crossref" },
];

const SUGGESTIONS = [
  "attention is all you need",
  "retrieval augmented generation evaluation",
  "satellite image segmentation transformer",
];

type SaveState = "saving" | "saved" | "error";

export function SearchPage() {
  const [searchParams, setSearchParams] = useSearchParams();
  const [query, setQuery] = useState(() => searchParams.get("q") ?? "");
  const [yearFrom, setYearFrom] = useState("");
  const [selectedSources, setSelectedSources] = useState<string[]>(
    ALL_SOURCES.map((s) => s.id),
  );
  const [results, setResults] = useState<SearchResult[] | null>(null);
  const [warnings, setWarnings] = useState<WarningMessage[]>([]);
  const [searchedQuery, setSearchedQuery] = useState("");
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<ApiError | null>(null);
  const [notice, setNotice] = useState<string | null>(null);
  const [saveStates, setSaveStates] = useState<Record<string, SaveState>>({});
  const [saveErrors, setSaveErrors] = useState<Record<string, string>>({});
  const compare = useCompare();

  const allSourcesSelected = selectedSources.length === ALL_SOURCES.length;

  function toggleSource(sourceId: string) {
    setSelectedSources((current) =>
      current.includes(sourceId)
        ? current.filter((item) => item !== sourceId)
        : [...current, sourceId],
    );
  }

  async function executeSearch(term: string) {
    const trimmed = term.trim();
    if (!trimmed) {
      setError(new ApiError("Enter a search query first.", { code: "INVALID_INPUT" }));
      return;
    }
    setLoading(true);
    setError(null);
    setNotice(null);
    try {
      const response = await searchPapers({
        query: trimmed,
        limit: 15,
        yearFrom: yearFrom ? Number(yearFrom) : undefined,
        sources:
          allSourcesSelected || selectedSources.length === 0 ? undefined : selectedSources,
      });
      setResults(response.envelope.data?.results ?? []);
      setWarnings(response.envelope.warnings);
      setSearchedQuery(trimmed);
      setSearchParams({ q: trimmed }, { replace: true });
    } catch (caught) {
      setError(asApiError(caught));
      setResults(null);
      setWarnings([]);
    } finally {
      setLoading(false);
    }
  }

  function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    void executeSearch(query);
  }

  async function handleSave(result: SearchResult) {
    setSaveStates((current) => ({ ...current, [result.paper_id]: "saving" }));
    setSaveErrors((current) => {
      const next = { ...current };
      delete next[result.paper_id];
      return next;
    });
    try {
      await saveToLibrary(result.paper_id, "search");
      setSaveStates((current) => ({ ...current, [result.paper_id]: "saved" }));
    } catch (caught) {
      setSaveStates((current) => ({ ...current, [result.paper_id]: "error" }));
      setSaveErrors((current) => ({
        ...current,
        [result.paper_id]: asApiError(caught).message,
      }));
    }
  }

  function handleCompare(result: SearchResult) {
    const outcome = compare.toggle({
      paper_id: result.paper_id,
      title: result.title,
      year: result.year,
    });
    if (outcome === "full") {
      setNotice(`Compare supports up to ${compare.max} papers. Remove one before adding another.`);
    } else {
      setNotice(null);
    }
  }

  return (
    <div className="rb-stack rb-stack--lg">
      <header style={{ borderBottom: "1px solid var(--rule)", paddingBottom: 16 }}>
        <div className="rb-small-caps muted">Discover</div>
        <h1 className="rb-display" style={{ fontSize: "clamp(2rem, 3.5vw, 2.75rem)" }}>
          Search the literature
        </h1>
        <p className="rb-reading muted" style={{ margin: "8px 0 0" }}>
          Query four academic sources, inspect access status, and open any paper to read with
          verified marginalia.
        </p>
      </header>

      <section
        aria-label="Paper search"
        style={{
          background: "var(--surface)",
          border: "1px solid var(--rule)",
          borderRadius: "var(--radius-paper)",
          padding: 20,
        }}
      >
        <form onSubmit={handleSubmit} role="search" className="rb-stack">
          <div className="rb-row" style={{ alignItems: "flex-end" }}>
            <div style={{ flex: "1 1 320px" }}>
              <label htmlFor="search-query" className="rb-small-caps" style={{ display: "block", marginBottom: 6 }}>
                Query
              </label>
              <Input
                id="search-query"
                type="search"
                value={query}
                onChange={(e) => setQuery(e.target.value)}
                placeholder="e.g. retrieval augmented generation evaluation"
                autoComplete="off"
                maxLength={500}
                required
              />
            </div>
            <div style={{ width: 130 }}>
              <label htmlFor="search-year" className="rb-small-caps" style={{ display: "block", marginBottom: 6 }}>
                Year from
              </label>
              <Input
                id="search-year"
                type="number"
                min={1900}
                max={2100}
                value={yearFrom}
                onChange={(e) => setYearFrom(e.target.value)}
                placeholder="Any"
              />
            </div>
            <Button variant="primary" type="submit" disabled={loading}>
              {loading ? "Searching…" : "Search"}
            </Button>
          </div>

          <div className="rb-row" role="group" aria-label="Academic sources">
            <span className="rb-small-caps muted">Sources:</span>
            {ALL_SOURCES.map((source) => (
              <label
                key={source.id}
                className="rb-row"
                style={{ gap: 6, fontSize: 13, cursor: "pointer" }}
              >
                <input
                  type="checkbox"
                  checked={selectedSources.includes(source.id)}
                  onChange={() => toggleSource(source.id)}
                />
                <span>{source.label}</span>
              </label>
            ))}
          </div>
        </form>
      </section>

      {notice ? <WarningNote code="COMPARE_LIMIT">{notice}</WarningNote> : null}

      {warnings.map((w, idx) => (
        <WarningNote key={`${w.code}-${idx}`} code={w.code}>
          {w.message}
        </WarningNote>
      ))}

      {error ? (
        <WarningNote code={error.code} tone="danger">
          <div>{error.message}</div>
          {error.code === "NO_TOKEN" ? (
            <div style={{ marginTop: 8 }}>
              <Link to="/settings" className="rb-btn rb-btn--secondary rb-btn--sm">
                Open settings
              </Link>
            </div>
          ) : null}
        </WarningNote>
      ) : null}

      {loading ? (
        <div className="rb-stack">
          <Skeleton height={88} />
          <Skeleton height={88} />
          <Skeleton height={88} />
        </div>
      ) : null}

      {!loading && results === null && !error ? (
        <EmptyState
          title="Begin a literature search"
          description="Try one of the sample queries below or enter a topic, author, or title."
          action={
            <div className="rb-row" style={{ justifyContent: "center" }}>
              {SUGGESTIONS.map((s) => (
                <Button
                  key={s}
                  variant="secondary"
                  size="sm"
                  onClick={() => {
                    setQuery(s);
                    void executeSearch(s);
                  }}
                >
                  {s}
                </Button>
              ))}
            </div>
          }
        />
      ) : null}

      {!loading && results !== null && results.length === 0 ? (
        <EmptyState
          title="No matching papers found"
          description={`No records matched “${searchedQuery}”. Broaden your terms or clear the year filter.`}
        />
      ) : null}

      {!loading && results && results.length > 0 ? (
        <section aria-label="Search results" className="rb-stack">
          <div className="rb-small-caps muted">
            {pluralize(results.length, "result")} for “{searchedQuery}”
          </div>
          <ol
            style={{
              listStyle: "none",
              margin: 0,
              padding: 0,
              borderTop: "1px solid var(--rule)",
            }}
          >
            {results.map((result) => {
              const call = result.arxiv_id
                ? `arXiv:${result.arxiv_id}`
                : result.doi
                  ? `doi:${result.doi}`
                  : result.paper_id.slice(0, 8);
              const saveState = saveStates[result.paper_id];
              const inCompare = compare.has(result.paper_id);
              return (
                <li
                  key={result.paper_id}
                  style={{
                    padding: "18px 0",
                    borderBottom: "1px solid var(--rule)",
                    display: "flex",
                    flexDirection: "column",
                    gap: 8,
                  }}
                >
                  <div className="rb-row" style={{ justifyContent: "space-between" }}>
                    <div className="badge-row">
                      <SourceBadge source={result.source} />
                      {result.year ? (
                        <span className="rb-mono muted" style={{ fontSize: 12 }}>
                          {result.year}
                        </span>
                      ) : null}
                      {result.venue ? (
                        <span className="muted" style={{ fontSize: 13 }}>
                          {result.venue}
                        </span>
                      ) : null}
                    </div>
                    <span className="rb-mono muted" style={{ fontSize: 12 }}>
                      {call}
                    </span>
                  </div>

                  <h2 style={{ fontFamily: "var(--font-reading)", fontSize: 21, margin: 0 }}>
                    <Link
                      to={`/papers/${result.paper_id}`}
                      style={{ color: "var(--ink)", textDecoration: "none" }}
                    >
                      {result.title}
                    </Link>
                  </h2>

                  <div className="muted" style={{ fontSize: 13.5 }}>
                    {formatAuthors(result.authors)}
                  </div>

                  {result.abstract_snippet ? (
                    <p
                      className="rb-reading"
                      style={{ margin: 0, fontSize: 15, color: "var(--graphite)" }}
                    >
                      {result.abstract_snippet}
                    </p>
                  ) : null}

                  <div className="rb-row" style={{ marginTop: 4 }}>
                    <Link
                      to={`/papers/${result.paper_id}`}
                      className="rb-btn rb-btn--primary rb-btn--sm"
                    >
                      Open paper
                    </Link>
                    <Button
                      variant="secondary"
                      size="sm"
                      disabled={saveState === "saving" || saveState === "saved"}
                      onClick={() => void handleSave(result)}
                    >
                      {saveState === "saving"
                        ? "Saving…"
                        : saveState === "saved"
                          ? "Saved"
                          : "Save to library"}
                    </Button>
                    <Button
                      variant={inCompare ? "secondary" : "quiet"}
                      size="sm"
                      onClick={() => handleCompare(result)}
                    >
                      {inCompare ? "In compare" : "Add to compare"}
                    </Button>
                    {result.link ? (
                      <a
                        href={result.link}
                        target="_blank"
                        rel="noreferrer noopener"
                        className="rb-btn rb-btn--quiet rb-btn--sm"
                      >
                        Source
                      </a>
                    ) : null}
                  </div>
                  {saveErrors[result.paper_id] ? (
                    <WarningNote code="SAVE_FAILED" tone="danger">
                      {saveErrors[result.paper_id]}
                    </WarningNote>
                  ) : null}
                </li>
              );
            })}
          </ol>
        </section>
      ) : null}
    </div>
  );
}
