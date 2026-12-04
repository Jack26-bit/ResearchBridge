import { useState } from "react";
import type { PaperOut, SourceRef, SummaryMode } from "../../api/types";
import { ExtractionPanel } from "./ExtractionPanel";

const MODES: Array<{ id: SummaryMode; label: string; description: string }> = [
  { id: "skim", label: "Skim", description: "Problem, method and headline results" },
  { id: "understand", label: "Understand", description: "Concepts, choices and context" },
  { id: "reproduce", label: "Reproduce", description: "Data, settings and implementation detail" },
];

export function SummaryTab({ paper, sources }: { paper: PaperOut; sources: SourceRef[] }) {
  const [mode, setMode] = useState<SummaryMode>("skim");

  return (
    <div>
      <div className="mode-selector" role="group" aria-label="Summary mode">
        {MODES.map((option) => (
          <button
            key={option.id}
            type="button"
            className={`mode${mode === option.id ? " mode--active" : ""}`}
            aria-pressed={mode === option.id}
            onClick={() => setMode(option.id)}
          >
            <span className="mode__label">{option.label}</span>
            <span className="mode__description">{option.description}</span>
          </button>
        ))}
      </div>
      <p className="hint">
        Every field is extracted only from indexed passages. Fields the paper does not report are
        labelled <strong>Not reported</strong>.
      </p>
      <ExtractionPanel paper={paper} sources={sources} kind="summary" mode={mode} />
    </div>
  );
}
