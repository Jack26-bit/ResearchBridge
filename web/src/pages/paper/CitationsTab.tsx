import { useState } from "react";
import { ApiError, getCitations } from "../../api/client";
import type { CitationDirection, CitationItem, PaperOut } from "../../api/types";
import { Badge, ProvenanceBadge, SourceBadge } from "../../components/Badge";
import { EmptyState, ErrorState, LoadingState } from "../../components/States";
import { WarningList } from "../../components/WarningList";
import { useAsync } from "../../hooks/useAsync";
import { formatAuthors, pluralize, sourceLabel } from "../../lib/format";

const DIRECTIONS: Array<{ id: CitationDirection; label: string }> = [
  { id: "both", label: "Both" },
  { id: "references", label: "References" },
  { id: "citing", label: "Citing papers" },
];

function citationUrl(item: CitationItem): string | null {
  if (item.url) {
    return item.url;
  }
  if (item.doi) {
    return `https://doi.org/${item.doi}`;
  }
  if (item.arxiv_id) {
    return `https://arxiv.org/abs/${item.arxiv_id}`;
  }
  return null;
}

function CitationCard({ item }: { item: CitationItem }) {
  const url = citationUrl(item);
  return (
    <article className="citation-card">
      <div className="citation-card__meta">
        <SourceBadge source={item.source} />
        <Badge tone="neutral">{sourceLabel(item.relationship)}</Badge>
        <ProvenanceBadge provenance={item.provenance} />
        {item.year ? <span>{item.year}</span> : null}
        {item.venue ? <span className="citation-card__venue">{item.venue}</span> : null}
      </div>
      <h3 className="citation-card__title">
        {url ? (
          <a href={url} target="_blank" rel="noreferrer noopener">
            {item.title} ↗
          </a>
        ) : (
          item.title
        )}
      </h3>
      <p className="citation-card__authors">{formatAuthors(item.authors)}</p>
    </article>
  );
}

export function CitationsTab({ paper }: { paper: PaperOut }) {
  const [direction, setDirection] = useState<CitationDirection>("both");
  const state = useAsync(
    async (signal) => {
      const { envelope } = await getCitations(paper.id, direction, 25, signal);
      if (!envelope.data) {
        throw new ApiError("The citation lookup returned no data.", { code: "BAD_RESPONSE" });
      }
      return { data: envelope.data, warnings: envelope.warnings };
    },
    [paper.id, direction],
  );

  const references = state.data?.data.references ?? [];
  const citing = state.data?.data.citing ?? [];
  const showReferences = direction !== "citing";
  const showCiting = direction !== "references";

  return (
    <div>
      <div className="segmented" role="group" aria-label="Citation direction">
        {DIRECTIONS.map((option) => (
          <button
            key={option.id}
            type="button"
            className={`segmented__button${direction === option.id ? " segmented__button--active" : ""}`}
            aria-pressed={direction === option.id}
            onClick={() => setDirection(option.id)}
          >
            {option.label}
          </button>
        ))}
      </div>

      {state.loading ? <LoadingState label="Looking up citation metadata…" /> : null}

      {state.error ? (
        <ErrorState
          error={state.error}
          title="Citations could not be loaded"
          onRetry={state.reload}
        />
      ) : null}

      {!state.loading && !state.error ? (
        <>
          <WarningList warnings={state.data?.warnings ?? []} />
          {references.length === 0 && citing.length === 0 ? (
            <EmptyState title="No citations found">
              The citation sources did not return references or citing papers for this record.
            </EmptyState>
          ) : (
            <div className="citation-groups">
              {showReferences ? (
                <section className="citation-group">
                  <h3 className="citation-group__title">
                    References
                    <span className="section-heading__count">{pluralize(references.length, "paper")}</span>
                  </h3>
                  {references.length ? (
                    <div className="citation-list">
                      {references.map((item, index) => (
                        <CitationCard key={`reference-${index}`} item={item} />
                      ))}
                    </div>
                  ) : (
                    <p className="hint">No references were returned.</p>
                  )}
                </section>
              ) : null}

              {showCiting ? (
                <section className="citation-group">
                  <h3 className="citation-group__title">
                    Citing papers
                    <span className="section-heading__count">{pluralize(citing.length, "paper")}</span>
                  </h3>
                  {citing.length ? (
                    <div className="citation-list">
                      {citing.map((item, index) => (
                        <CitationCard key={`citing-${index}`} item={item} />
                      ))}
                    </div>
                  ) : (
                    <p className="hint">No citing papers were returned.</p>
                  )}
                </section>
              ) : null}
            </div>
          )}
        </>
      ) : null}
    </div>
  );
}
