import type { ExtractedField, PaperOut, SourceRef } from "../api/types";
import { humanize } from "../lib/format";
import { ProvenanceBadge, StatusBadge } from "./Badge";
import { EvidenceList } from "./Evidence";
import { ValueView } from "./ValueView";

export function FieldCard({
  field,
  index,
  paper,
  sources,
}: {
  field: ExtractedField;
  index: number;
  paper: PaperOut;
  sources: SourceRef[];
}) {
  const name = field.name ?? `Field ${index + 1}`;
  const provenance = field.evidence[0]?.provenance ?? "published";

  return (
    <article className="field-card">
      <header className="field-card__header">
        <h3>{humanize(name)}</h3>
        <div className="badge-row">
          <StatusBadge status={field.status} />
          {field.status === "found" ? <ProvenanceBadge provenance={provenance} /> : null}
        </div>
      </header>

      {field.status === "found" ? (
        <>
          <ValueView value={field.value} />
          <EvidenceList evidence={field.evidence} paper={paper} sources={sources} />
        </>
      ) : (
        <p className="not-reported">
          This paper does not report <strong>{humanize(name)}</strong> in the indexed text.
        </p>
      )}
    </article>
  );
}
