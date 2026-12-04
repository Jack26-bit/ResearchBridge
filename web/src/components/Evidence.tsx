import { useId, useState } from "react";
import type { Evidence, PaperOut, SourceRef } from "../api/types";
import { ConfidenceBadge, ProvenanceBadge } from "./Badge";

export function sourceUrlForEvidence(
  item: Evidence,
  sources: SourceRef[] = [],
  paper?: PaperOut | null,
): string | null {
  const fromEnvelope = sources.find((source) => source.paper_id === item.paper_id)?.url;
  if (fromEnvelope) {
    return fromEnvelope;
  }
  if (paper && paper.id === item.paper_id) {
    if (paper.url) {
      return paper.url;
    }
    if (paper.doi) {
      return `https://doi.org/${paper.doi}`;
    }
    if (paper.arxiv_id) {
      return `https://arxiv.org/abs/${paper.arxiv_id}`;
    }
  }
  return null;
}

interface EvidenceListProps {
  evidence: Evidence[];
  sources?: SourceRef[];
  paper?: PaperOut | null;
  label?: string;
  compact?: boolean;
}

export function EvidenceList({
  evidence,
  sources = [],
  paper = null,
  label = "Evidence",
  compact = false,
}: EvidenceListProps) {
  const [open, setOpen] = useState(false);
  const panelId = useId();

  if (evidence.length === 0) {
    return <span className="evidence-empty">No evidence available</span>;
  }

  const first = evidence[0];
  const location = `${first.section}${first.page !== null && first.page !== undefined ? ` · page ${first.page}` : ""}`;

  return (
    <div className={`evidence${compact ? " evidence--compact" : ""}${open ? " evidence--open" : ""}`}>
      <button
        type="button"
        className="evidence__trigger"
        aria-expanded={open}
        aria-controls={panelId}
        onClick={() => setOpen((current) => !current)}
      >
        <span className="evidence__icon" aria-hidden="true">
          ◈
        </span>
        <span>
          {label} <span className="evidence__count">{evidence.length}</span>
        </span>
        <span className="evidence__chevron" aria-hidden="true">
          {open ? "▴" : "▾"}
        </span>
      </button>

      <div className="evidence__hover" aria-hidden="true">
        <span className="evidence__hover-location">{location}</span>
        <span className="evidence__hover-excerpt">{first.excerpt}</span>
      </div>

      {open ? (
        <div className="evidence__panel" id={panelId}>
          {evidence.map((item, index) => {
            const url = sourceUrlForEvidence(item, sources, paper);
            return (
              <article className="evidence__item" key={`${item.chunk_id}-${index}`}>
                <header className="evidence__meta">
                  <span className="evidence__location">
                    {item.section}
                    {item.page !== null && item.page !== undefined ? ` · page ${item.page}` : ""}
                  </span>
                  <span className="badge-row">
                    <ConfidenceBadge confidence={item.confidence} />
                    <ProvenanceBadge provenance={item.provenance} />
                  </span>
                </header>
                <blockquote className="evidence__excerpt">{item.excerpt}</blockquote>
                <footer className="evidence__footer">
                  <span className="muted evidence__chunk">Chunk {item.chunk_id.slice(0, 8)}</span>
                  {url ? (
                    <a href={url} target="_blank" rel="noreferrer noopener">
                      View source ↗
                    </a>
                  ) : (
                    <span className="muted">Source link unavailable</span>
                  )}
                </footer>
              </article>
            );
          })}
        </div>
      ) : null}
    </div>
  );
}
