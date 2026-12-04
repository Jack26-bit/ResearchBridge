import { useState } from "react";
import type {
  CompareCell,
  CompareMatrix,
  PaperOut,
  ResearchGapsData,
  SourceRef,
  WarningMessage,
} from "../../../../shared/api/types";
import { Badge, ProvenanceBadge } from "../../../../shared/components/Badge";
import { EvidenceList } from "../../../../shared/components/Evidence";
import { FutureScopeCard } from "../../../../shared/components/FutureScopeCard";
import { WarningList } from "../../../../shared/components/WarningList";
import { humanize, pluralize } from "../../../../shared/lib/format";
import type { TrayItem } from "../../shared/protocol";
import { MAX_TRAY_ITEMS } from "../../shared/protocol";
import {
  ApiError,
  asApiError,
  comparePapers,
  getResearchGaps,
} from "../api";
import { EmptyState, ErrorState, InlineNotice, LoadingState } from "../components/States";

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
  tray,
  sources,
}: {
  matrix: CompareMatrix;
  tray: TrayItem[];
  sources: SourceRef[];
}) {
  const titles = new Map(tray.map((item) => [item.paper_id, item.title]));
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

export function CompareTab({
  paper,
  tray,
  onAddCurrent,
  onRemove,
  onClear,
}: {
  paper: PaperOut | null;
  tray: TrayItem[];
  onAddCurrent: () => void;
  onRemove: (paperId: string) => void;
  onClear: () => void;
}) {
  const [selectedAspects, setSelectedAspects] = useState<string[]>(ALL_ASPECTS);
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

  const selectedIds = tray.map((item) => item.paper_id);
  const selectionChanged =
    matrix !== null && comparedIds.join(",") !== selectedIds.join(",");

  function toggleAspect(aspect: string) {
    setSelectedAspects((current) =>
      current.includes(aspect)
        ? current.filter((item) => item !== aspect)
        : [...current, aspect],
    );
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
      const response = await getResearchGaps(ids, 20);
      setGaps(response.envelope.data);
      setGapWarnings(response.envelope.warnings);
    } catch (caught) {
      setGapsError(asApiError(caught));
    } finally {
      setGapsLoading(false);
    }
  }

  async function runCompare() {
    if (tray.length < 2) {
      setNotice("Choose at least two papers to compare.");
      return;
    }
    if (selectedAspects.length === 0) {
      setNotice("Choose at least one aspect to compare.");
      return;
    }

    const ids = tray.map((item) => item.paper_id);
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

  const alreadyInTray = paper ? tray.some((item) => item.paper_id === paper.id) : false;

  return (
    <div>
      <p className="hint">
        Compare two to {MAX_TRAY_ITEMS} papers across architecture, data, metrics, results and
        limitations. Verified future scope is merged across the same set.
      </p>

      {notice ? <InlineNotice tone="warning">{notice}</InlineNotice> : null}

      <section className="card" aria-labelledby="ext-tray-heading">
        <div className="section-heading">
          <h2 id="ext-tray-heading">Compare tray</h2>
          <span className="section-heading__count">
            {tray.length} of {MAX_TRAY_ITEMS}
          </span>
        </div>

        {tray.length === 0 ? (
          <EmptyState title="No papers in the compare tray">
            Load a paper, then use Add to compare. You can add up to {MAX_TRAY_ITEMS} papers.
          </EmptyState>
        ) : (
          <ol className="selection-list">
            {tray.map((item, index) => (
              <li key={item.paper_id}>
                <span className="selection-list__index">{index + 1}</span>
                <div className="selection-list__body">
                  <strong>{item.title}</strong>
                  <span className="muted">{item.year ?? "Year not reported"}</span>
                </div>
                <button
                  type="button"
                  className="button button--ghost button--small"
                  onClick={() => onRemove(item.paper_id)}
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
          <button
            type="button"
            className="button button--secondary button--small"
            onClick={onAddCurrent}
            disabled={!paper || alreadyInTray}
          >
            {alreadyInTray ? "Current paper is in the tray" : "Add current paper"}
          </button>
          {tray.length > 0 ? (
            <button
              type="button"
              className="button button--ghost button--small"
              onClick={() => {
                onClear();
                setMatrix(null);
                setGaps(null);
                setNotice(null);
              }}
            >
              Clear all
            </button>
          ) : null}
          <button
            type="button"
            className="button button--primary"
            onClick={() => void runCompare()}
            disabled={tray.length < 2 || selectedAspects.length === 0 || compareLoading}
          >
            {compareLoading ? "Comparing…" : `Compare ${tray.length} papers`}
          </button>
        </div>
      </section>

      {compareError ? (
        <ErrorState
          error={compareError}
          title="The comparison could not be completed"
          onRetry={() => void runCompare()}
        />
      ) : null}

      {selectionChanged ? (
        <InlineNotice tone="warning">
          The tray changed. Run the comparison again to refresh the matrix and merged future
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
          {matrix.pending && matrix.pending.length > 0 ? (
            <InlineNotice tone="warning">
              Some papers are still being indexed. The matrix will be complete after ingestion
              finishes; try again in a moment.
            </InlineNotice>
          ) : null}

          <article className="card compare-summary">
            <div className="section-heading">
              <h2>Comparison summary</h2>
              <ProvenanceBadge provenance={matrix.summary_provenance} />
            </div>
            <p>{matrix.summary}</p>
            <EvidenceList evidence={matrix.summary_evidence} sources={compareSources} />
          </article>

          <MatrixTable matrix={matrix} tray={tray} sources={compareSources} />

          <section className="card" aria-labelledby="ext-merged-heading">
            <div className="section-heading">
              <h2 id="ext-merged-heading">Merged future scope</h2>
              {gaps ? (
                <span className="section-heading__count">
                  {pluralize(gaps.gaps.length, "gap")}
                </span>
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
                    None of the selected papers reported a future-work, limitation or
                    open-problem statement in the indexed text.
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
    </div>
  );
}
