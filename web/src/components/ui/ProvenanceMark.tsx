import type { Provenance } from "../../api/types";
import { ProvenanceBadge } from "../Badge";

export function ProvenanceMark({ provenance }: { provenance: Provenance }) {
  return <ProvenanceBadge provenance={provenance} />;
}

export function ProvenanceLegend() {
  return (
    <div className="rb-provenance-legend" aria-label="Provenance legend">
      <span style={{ display: "inline-flex", alignItems: "center", gap: 8 }}>
        <ProvenanceBadge provenance="published" />
        <span>Stated verbatim or extracted from the paper</span>
      </span>
      <span style={{ display: "inline-flex", alignItems: "center", gap: 8 }}>
        <ProvenanceBadge provenance="ai_suggested" />
        <span className="rb-ai-text">Inferred or synthesised; verify against evidence</span>
      </span>
    </div>
  );
}
