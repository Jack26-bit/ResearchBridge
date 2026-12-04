import { useState, type FormEvent } from "react";
import { Link, useSearchParams } from "react-router-dom";
import {
  ApiError,
  asApiError,
  saveToLibrary,
  searchPapers,
} from "../api/client";
import type { SearchResult, WarningMessage } from "../api/types";
import { SourceBadge } from "../components/Badge";
import {
  EmptyState,
  ErrorState,
  InlineNotice,
  LoadingState,
} from "../components/States";
import { WarningList } from "../components/WarningList";
import { useCompare } from "../compare/CompareContext";
import { formatAuthors, pluralize } from "../lib/format";

const ALL_SOURCES = [
  { id: "arxiv", label: "arXiv" },
  { id: "openalex", label: "OpenAlex" },
  { id: "semanticscholar", label: "Semantic Scholar" },
  { id: "crossref", label: "Crossref" },
];

const SUGGESTIONS = [
  "retrieval augmented generation evaluation",
  "diffusion models for image generation",
  "graph neural networks for drug discovery",
];

type SaveState = "saving" | "saved" | "error";

export function SearchPage() {
  const [searchParams, setSearchParams] = useSearchParams();
  const [query, setQuery] = useState(() => searchParams.get("q") ?? "");
  const [yearFrom, setYearFrom] = useState("");
  const [selectedSources, setSelectedSources] = useState<string[]>(
    ALL_SOURCES.map((source) => source.id),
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

  function applySuggestion(suggestion: string) {
    setQuery(suggestion);
    void executeSearch(suggestion);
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
    <div className="page">
      <header className="page-header">
        <div>
          <p className="eyebrow">Discover</p>
          <h1>Search the literature</h1>
          <p className="page-header__lede">
            Find open-access papers across four sources, then read, compare and question them
            with every claim tied to a verified excerpt.
          </p>
        </div>
      </header>

      <section className="card search-panel" aria-label="Paper search">
        <form className="search-form" onSubmit={handleSubmit} role="search">
          <div className="field field--grow">
            <label htmlFor="search-query">Query</label>
            <input
              id="search-query"
              type="search"
              value={query}
              onChange={(event) => setQuery(event.target.value)}
              placeholder="e.g. retrieval augmented generation evaluation"
              autoComplete="off"
              maxLength={500}
              required
            />
          </div>
          <div className="field field--year">
            <label htmlFor="search-year">Year from</label>
            <input
              id="search-year"
              type="number"
              min={1900}
              max={2100}
              value={yearFrom}
              onChange={(event) => setYearFrom(event.target.value)}
              placeholder="Any"
            />
          </div>
          <button className="button button--primary search-form__submit" type="submit" disabled={loading}>
            {loading ? "Searching…" : "Search"}
          </button>
        </form>

        <fieldset className="source-filter">
          <legend>Sources</legend>
          <div className="source-filter__options">
            {ALL_SOURCES.map((source) => (
              <label className="checkbox" key={source.id}>
                <input
                  type="checkbox"
                  checked={selectedSources.includes(source.id)}
                  onChange={() => toggleSource(source.id)}
                />
                <span>{source.label}</span>
              </label>
            ))}
          </div>
          <p className="hint">
            {selectedSources.length === 0
              ? "No source filter is selected, so every source will be searched."
              : `${selectedSources.length} of ${ALL_SOURCES.length} sources selected.`}
          </p>
        </fieldset>
      </section>

      {error ? (
        <ErrorState
          error={error}
          title="Search failed"
          onRetry={() => void executeSearch(query)}
        />
      ) : null}

      {notice ? <InlineNotice tone="warning">{notice}</InlineNotice> : null}

      {loading ? <LoadingState label="Searching academic sources…" detail="This can take a few seconds." /> : null}

      {!loading && results !== null ? (
        <section className="results" aria-label="Search results">
          <div className="section-heading">
            <h2>
              Results for <span className="section-heading__query">“{searchedQuery}”</span>
            </h2>
            <span className="section-heading__count">{pluralize(results.length, "paper")}</span>
          </div>

          <WarningList warnings={warnings} />

          {results.length === 0 ? (
            <EmptyState title="No papers found">
              Try broader keywords, remove the year filter, or search another source.
            </EmptyState>
          ) : (
            <div className="paper-list">
              {results.map((result) => {
                const saveState = saveStates[result.paper_id];
                const inCompare = compare.has(result.paper_id);
                return (
                  <article className="paper-card" key={result.paper_id}>
                    <div className="paper-card__meta">
                      <SourceBadge source={result.source} />
                      {result.year ? <span>{result.year}</span> : null}
                      {result.venue ? <span className="paper-card__venue">{result.venue}</span> : null}
                    </div>
                    <h3 className="paper-card__title">
                      <Link to={`/papers/${result.paper_id}`}>{result.title}</Link>
                    </h3>
                    <p className="paper-card__authors">{formatAuthors(result.authors)}</p>
                    {result.abstract_snippet ? (
                      <p className="paper-card__abstract">{result.abstract_snippet}</p>
                    ) : null}
                    <div className="paper-card__actions">
                      <Link
                        className="button button--primary button--small"
                        to={`/papers/${result.paper_id}`}
                      >
                        Open paper
                      </Link>
                      <button
                        type="button"
                        className="button button--secondary button--small"
                        onClick={() => void handleSave(result)}
                        disabled={saveState === "saving" || saveState === "saved"}
                      >
                        {saveState === "saving"
                          ? "Saving…"
                          : saveState === "saved"
                            ? "Saved ✓"
                            : "Save"}
                      </button>
                      <button
                        type="button"
                        className={`button button--ghost button--small${inCompare ? " is-active" : ""}`}
                        aria-pressed={inCompare}
                        onClick={() => handleCompare(result)}
                      >
                        {inCompare ? "In compare" : "Compare"}
                      </button>
                      {result.link ? (
                        <a
                          className="text-link"
                          href={result.link}
                          target="_blank"
                          rel="noreferrer noopener"
                        >
                          Source ↗
                        </a>
                      ) : null}
                    </div>
                    {saveState === "error" && saveErrors[result.paper_id] ? (
                      <p className="form-error" role="alert">
                        {saveErrors[result.paper_id]}
                      </p>
                    ) : null}
                  </article>
                );
              })}
            </div>
          )}
        </section>
      ) : null}

      {!loading && results === null && !error ? (
        <EmptyState
          title="Start with a question"
          action={
            <div className="suggestion-row">
              {SUGGESTIONS.map((suggestion) => (
                <button
                  type="button"
                  className="suggestion"
                  key={suggestion}
                  onClick={() => applySuggestion(suggestion)}
                >
                  {suggestion}
                </button>
              ))}
            </div>
          }
        >
          Search by topic, method or paper title. Results are stored locally so you can open,
          save and compare them.
        </EmptyState>
      ) : null}
    </div>
  );
}
