import type { FutureScopeItem, PaperOut, SourceRef } from "../api/types";
import { futureScopeLabel } from "../lib/format";
import { Badge, ConfidenceBadge, ProvenanceBadge } from "./Badge";
import { EvidenceList } from "./Evidence";

export function FutureScopeCard({
  item,
  paper,
  sources,
  paperTitle,
}: {
  item: FutureScopeItem;
  paper?: PaperOut | null;
  sources: SourceRef[];
  paperTitle?: string;
}) {
  return (
    <article className={`future-card future-card--${item.type}`}>
      <header className="future-card__header">
        <div className="badge-row">
          <Badge tone="info">{futureScopeLabel(item.type)}</Badge>
          <ConfidenceBadge confidence={item.confidence} />
          <ProvenanceBadge provenance={item.provenance} />
        </div>
        {paperTitle ? <span className="future-card__paper">{paperTitle}</span> : null}
      </header>
      <p className="future-card__text">{item.text}</p>
      <EvidenceList evidence={item.evidence} paper={paper} sources={sources} />
    </article>
  );
}
