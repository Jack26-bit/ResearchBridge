import { useState, type FormEvent } from "react";
import { Link } from "react-router-dom";
import {
  ApiError,
  asApiError,
  comparePapers,
  getLibrary,
  getResearchGaps,
  searchPapers,
} from "../api/client";
import type {
  CompareCell,
  CompareMatrix,
  LibraryItemOut,
  ResearchGapsData,
  SearchResult,
  SourceRef,
  WarningMessage,
} from "../api/types";
import { Badge, ProvenanceBadge } from "../components/Badge";
import { EvidenceList } from "../components/Evidence";
import { FutureScopeCard } from "../components/FutureScopeCard";
import {
  EmptyState,
  ErrorState,
  InlineNotice,
  LoadingState,
} from "../components/States";
import { WarningList } from "../components/WarningList";
import { useCompare } from "../compare/CompareContext";
import { useAsync } from "../hooks/useAsync";
import { formatAuthors, humanize, pluralize } from "../lib/format";

const ALL_ASPECTS = ["architecture", "dataset", "metrics", "results", "limitations"];

function CompareCellView({
  cell,
  sources,
}: {
  cell: CompareCell;
  sources: SourceRef[];
}) {
  if (cell.status === "not_reported") {
    return <Badge tone="warning">Not reported</Badge>;
  }
  return (
    <div className="matrix-cell">
      <p>{cell.value ?? "No value"}</p>
      <EvidenceList evidence={cell.evidence} sources={sources} compact />
    </div>
  );
}

function MatrixTable({
  matrix,
  items,
  sources,
}: {
  matrix: CompareMatrix;
  items: Array<{ paper_id: string; title: string }>;
  sources: SourceRef[];
}) {
  const titles = new Map(items.map((item) => [item.paper_id, item.title]));
  return (
    <div className="matrix-wrap">
      <table className="matrix">
        <caption className="sr-only">
          Comparison of {matrix.papers.length} papers across {matrix.aspects.join(", ")}
        </caption>
        <thead>
          <tr>
            <th scope="col">Aspect</th>
            {matrix.papers.map((paperId) => (
              <th scope="col" key={paperId}>
                {titles.get(paperId) ?? paperId}
              </th>
            ))}
          </tr>
        </thead>
        <tbody>
          {matrix.aspects.map((aspect) => (
            <tr key={aspect}>
              <th scope="row">{humanize(aspect)}</th>
              {matrix.papers.map((paperId) => {
                const cell = matrix.cells[paperId]?.[aspect];
                return (
                  <td key={`${paperId}-${aspect}`}>
                    {cell ? (
                      <CompareCellView cell={cell} sources={sources} />
                    ) : (
                      <span className="muted">No data</span>
                    )}
                  </td>
                );
              })}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

export function ComparePage() {
  const compare = useCompare();
  const [selectedAspects, setSelectedAspects] = useState<string[]>(ALL_ASPECTS);
  const [pickerQuery, setPickerQuery] = useState("");
  const [pickerResults, setPickerResults] = useState<SearchResult[] | null>(null);
  const [pickerWarnings, setPickerWarnings] = useState<WarningMessage[]>([]);
  const [pickerLoading, setPickerLoading] = useState(false);
  const [pickerError, setPickerError] = useState<ApiError | null>(null);
  const [matrix, setMatrix] = useState<CompareMatrix | null>(null);
  const [compareSources, setCompareSources] = useState<SourceRef[]>([]);
  const [compareWarnings, setCompareWarnings] = useState<WarningMessage[]>([]);
  const [compareLoading, setCompareLoading] = useState(false);
  const [compareError, setCompareError] = useState<ApiError | null>(null);
  const [comparedIds, setComparedIds] = useState<string[]>([]);
  const [gaps, setGaps] = useState<ResearchGapsData | null>(null);
  const [gapWarnings, setGapWarnings] = useState<WarningMessage[]>([]);
  const [gapsLoading, setGapsLoading] = useState(false);
  const [gapsError, setGapsError] = useState<ApiError | null>(null);
  const [notice, setNotice] = useState<string | null>(null);

  const libraryState = useAsync(async (signal) => {
    const { envelope } = await getLibrary(signal);
    return envelope.data?.items ?? [];
  }, []);

  const selectedIds = compare.items.map((item) => item.paper_id);
  const selectionChanged =
    matrix !== null && comparedIds.join(",") !== selectedIds.join(",");

  function toggleAspect(aspect: string) {
    setSelectedAspects((current) =>
      current.includes(aspect)
        ? current.filter((item) => item !== aspect)
        : [...current, aspect],
    );
  }

  function togglePaper(item: { paper_id: string; title: string; year?: number | null }) {
    const outcome = compare.toggle(item);
    if (outcome === "full") {
      setNotice(`Compare supports up to ${compare.max} papers. Remove one before adding another.`);
    } else {
      setNotice(null);
    }
  }

  async function runPickerSearch(term: string) {
    const trimmed = term.trim();
    if (!trimmed) {
      return;
    }
    setPickerLoading(true);
    setPickerError(null);
    try {
      const response = await searchPapers({ query: trimmed, limit: 8 });
      setPickerResults(response.envelope.data?.results ?? []);
      setPickerWarnings(response.envelope.warnings);
    } catch (caught) {
      setPickerError(asApiError(caught));
      setPickerResults(null);
      setPickerWarnings([]);
    } finally {
      setPickerLoading(false);
    }
  }

  function handlePickerSearch(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    void runPickerSearch(pickerQuery);
  }

  async function loadGaps(ids: string[]) {
    if (ids.length < 2) {
      return;
    }
    setGapsLoading(true);
    setGapsError(null);
    setGaps(null);
    setGapWarnings([]);
    try {
      const response = await getResearchGaps({ paperIds: ids, maxItems: 20 });
      setGaps(response.envelope.data);
      setGapWarnings(response.envelope.warnings);
    } catch (caught) {
      setGapsError(asApiError(caught));
    } finally {
      setGapsLoading(false);
    }
  }

  async function runCompare() {
    if (compare.items.length < 2) {
      setNotice("Choose at least two papers to compare.");
      return;
    }
    if (selectedAspects.length === 0) {
      setNotice("Choose at least one aspect to compare.");
      return;
    }

    const ids = compare.items.map((item) => item.paper_id);
    setCompareLoading(true);
    setCompareError(null);
    setNotice(null);
    setMatrix(null);
    setGaps(null);
    setGapsError(null);
    setGapWarnings([]);

    try {
      const { envelope } = await comparePapers(ids, selectedAspects);
      if (!envelope.data) {
        throw new ApiError("The comparison returned no matrix.", { code: "BAD_RESPONSE" });
      }
      setMatrix(envelope.data);
      setCompareSources(envelope.sources);
      setCompareWarnings(envelope.warnings);
      setComparedIds(ids);
      await loadGaps(ids);
    } catch (caught) {
      setCompareError(asApiError(caught));
      setMatrix(null);
      setCompareWarnings([]);
    } finally {
      setCompareLoading(false);
    }
  }

  return (
    <div className="page">
      <header className="page-header">
        <div>
          <p className="eyebrow">Synthesize</p>
          <h1>Compare papers</h1>
          <p className="page-header__lede">
            Choose two to six papers. Compare architecture, data, metrics, results and
            limitations, then see their verified future scope merged in one place.
          </p>
        </div>
      </header>

      {notice ? <InlineNotice tone="warning">{notice}</InlineNotice> : null}

      <div className="compare-layout">
        <section className="card" aria-labelledby="selected-heading">
          <div className="section-heading">
            <h2 id="selected-heading">Selected papers</h2>
            <span className="section-heading__count">
              {compare.items.length} of {compare.max}
            </span>
          </div>

          {compare.items.length === 0 ? (
            <EmptyState title="No papers selected">
              Add papers from your library or search below. You can also add them from the search
              results.
            </EmptyState>
          ) : (
            <ol className="selection-list">
              {compare.items.map((item, index) => (
                <li key={item.paper_id}>
                  <span className="selection-list__index">{index + 1}</span>
                  <div className="selection-list__body">
                    <strong>{item.title}</strong>
                    <span className="muted">{item.year ?? "Year not reported"}</span>
                  </div>
                  <button
                    type="button"
                    className="button button--ghost button--small"
                    onClick={() => compare.remove(item.paper_id)}
                  >
                    Remove
                  </button>
                </li>
              ))}
            </ol>
          )}

          <fieldset className="aspect-filter">
            <legend>Compare aspects</legend>
            <div className="source-filter__options">
              {ALL_ASPECTS.map((aspect) => (
                <label className="checkbox" key={aspect}>
                  <input
                    type="checkbox"
                    checked={selectedAspects.includes(aspect)}
                    onChange={() => toggleAspect(aspect)}
                  />
                  <span>{humanize(aspect)}</span>
                </label>
              ))}
            </div>
          </fieldset>

          <div className="toolbar toolbar--end">
            {compare.items.length > 0 ? (
              <button
                type="button"
                className="button button--ghost button--small"
                onClick={compare.clear}
              >
                Clear all
              </button>
            ) : null}
            <button
              type="button"
              className="button button--primary"
              onClick={() => void runCompare()}
              disabled={
                compare.items.length < 2 ||
                selectedAspects.length === 0 ||
                compareLoading
              }
            >
              {compareLoading ? "Comparing…" : `Compare ${compare.items.length} papers`}
            </button>
          </div>
        </section>

        <section className="card" aria-labelledby="library-picker-heading">
          <div className="section-heading">
            <h2 id="library-picker-heading">From your library</h2>
            {libraryState.data ? (
              <span className="section-heading__count">
                {pluralize(libraryState.data.length, "paper")}
              </span>
            ) : null}
          </div>

          {libraryState.loading ? <LoadingState label="Loading your library…" /> : null}
          {libraryState.error ? (
            <ErrorState
              error={libraryState.error}
              title="Library unavailable"
              onRetry={libraryState.reload}
              compact
            />
          ) : null}
          {!libraryState.loading && !libraryState.error && libraryState.data?.length === 0 ? (
            <EmptyState
              title="Your library is empty"
              action={
                <Link className="button button--secondary button--small" to="/search">
                  Search papers
                </Link>
              }
            />
          ) : null}
          {libraryState.data && libraryState.data.length > 0 ? (
            <ul className="picker-list">
              {libraryState.data.map((item: LibraryItemOut) => {
                const selected = compare.has(item.paper.id);
                return (
                  <li key={item.paper.id}>
                    <div className="picker-list__body">
                      <strong>{item.paper.title}</strong>
                      <span className="muted">
                        {formatAuthors(item.paper.authors)} · {item.paper.year ?? "n.d."}
                      </span>
                    </div>
                    <button
                      type="button"
                      className={`button button--small ${selected ? "button--ghost" : "button--secondary"}`}
                      onClick={() =>
                        togglePaper({
                          paper_id: item.paper.id,
                          title: item.paper.title,
                          year: item.paper.year,
                        })
                      }
                    >
                      {selected ? "Remove" : "Add"}
                    </button>
                  </li>
                );
              })}
            </ul>
          ) : null}
        </section>

        <section className="card compare-search" aria-labelledby="compare-search-heading">
          <div className="section-heading">
            <h2 id="compare-search-heading">Search for more papers</h2>
          </div>
          <form className="picker-search" onSubmit={handlePickerSearch} role="search">
            <label className="sr-only" htmlFor="compare-query">
              Search papers to add to the comparison
            </label>
            <input
              id="compare-query"
              type="search"
              value={pickerQuery}
              onChange={(event) => setPickerQuery(event.target.value)}
              placeholder="Search by topic or title"
            />
            <button className="button button--secondary" type="submit" disabled={pickerLoading}>
              {pickerLoading ? "Searching…" : "Search"}
            </button>
          </form>

          {pickerError ? (
            <ErrorState
              error={pickerError}
              title="Search failed"
              onRetry={() => void runPickerSearch(pickerQuery)}
              compact
            />
          ) : null}

          {pickerResults !== null ? (
            <>
              <WarningList warnings={pickerWarnings} />
              {pickerResults.length === 0 ? (
                <p className="hint">No papers matched that search.</p>
              ) : (
                <ul className="picker-list">
                  {pickerResults.map((result) => {
                    const selected = compare.has(result.paper_id);
                    return (
                      <li key={result.paper_id}>
                        <div className="picker-list__body">
                          <strong>{result.title}</strong>
                          <span className="muted">
                            {formatAuthors(result.authors)} · {result.year ?? "n.d."}
                          </span>
                        </div>
                        <button
                          type="button"
                          className={`button button--small ${selected ? "button--ghost" : "button--secondary"}`}
                          onClick={() =>
                            togglePaper({
                              paper_id: result.paper_id,
                              title: result.title,
                              year: result.year,
                            })
                          }
                        >
                          {selected ? "Remove" : "Add"}
                        </button>
                      </li>
                    );
                  })}
                </ul>
              )}
            </>
          ) : null}
        </section>
      </div>

      {compareError ? (
        <ErrorState
          error={compareError}
          title="The comparison could not be completed"
          onRetry={() => void runCompare()}
        />
      ) : null}

      {selectionChanged ? (
        <InlineNotice tone="warning">
          The selection changed. Run the comparison again to refresh the matrix and merged future
          scope.
        </InlineNotice>
      ) : null}

      {compareLoading ? (
        <LoadingState
          label="Comparing the selected papers…"
          detail="Each paper is checked for indexed full text first."
        />
      ) : null}

      {!compareLoading && matrix ? (
        <section className="compare-results" aria-label="Comparison results">
          <WarningList warnings={compareWarnings} />

          <article className="card compare-summary">
            <div className="section-heading">
              <h2>Comparison summary</h2>
              <ProvenanceBadge provenance={matrix.summary_provenance} />
            </div>
            <p>{matrix.summary}</p>
            <EvidenceList evidence={matrix.summary_evidence} sources={compareSources} />
          </article>

          <MatrixTable matrix={matrix} items={compare.items} sources={compareSources} />

          <section className="card" aria-labelledby="merged-heading">
            <div className="section-heading">
              <h2 id="merged-heading">Merged future scope</h2>
              {gaps ? (
                <span className="section-heading__count">{pluralize(gaps.gaps.length, "gap")}</span>
              ) : null}
            </div>
            <p className="hint">
              Verified future-work, limitation and open-problem statements aggregated across the
              selected papers.
            </p>

            {gapsLoading ? (
              <LoadingState label="Merging future scope across the selected papers…" />
            ) : null}
            {gapsError ? (
              <ErrorState
                error={gapsError}
                title="Merged future scope could not be loaded"
                onRetry={() => void loadGaps(comparedIds)}
              />
            ) : null}
            {!gapsLoading && !gapsError && gaps ? (
              <>
                <WarningList warnings={gapWarnings} />
                {gaps.gaps.length === 0 ? (
                  <EmptyState title="No verified future scope found">
                    None of the selected papers reported a future-work, limitation or open-problem
                    statement in the indexed text.
                  </EmptyState>
                ) : (
                  <div className="future-list">
                    {gaps.gaps.map((gap, index) => (
                      <FutureScopeCard
                        key={`${gap.paper_id}-${index}`}
                        item={gap}
                        sources={compareSources}
                        paperTitle={gap.paper_title}
                      />
                    ))}
                  </div>
                )}
              </>
            ) : null}
          </section>
        </section>
      ) : null}

      {!compareLoading && !matrix && !compareError && compare.items.length === 0 ? (
        <EmptyState
          title="Choose papers to begin"
          action={
            <Link className="button button--primary" to="/search">
              Search papers
            </Link>
          }
        >
          You can also add papers from your library or with the search box above.
        </EmptyState>
      ) : null}
    </div>
  );
}
