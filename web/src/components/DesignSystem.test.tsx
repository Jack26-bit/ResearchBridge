import { render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { useState } from "react";
import { describe, expect, it, vi } from "vitest";
import type { Evidence, ExtractedField } from "../api/types";
import { ComparisonMatrix } from "./ui/ComparisonMatrix";
import { ProvenanceLegend, ProvenanceMark } from "./ui/ProvenanceMark";
import { ReferenceNumeral, Sidenote } from "./ui/Sidenote";
import { SettingsProvider, useSettings } from "../settings/SettingsContext";

const SAMPLE_EV: Evidence = {
  paper_id: "p-1",
  chunk_id: "chunk-abcd1234",
  section: "results",
  page: 8,
  excerpt: "The big Transformer model achieves 28.4 BLEU.",
  provenance: "published",
  confidence: "high",
};

function LinkedSidenoteHarness({ onView }: { onView: (ev: Evidence) => void }) {
  const [active, setActive] = useState<number | null>(null);
  return (
    <div>
      <ReferenceNumeral
        index={1}
        active={active === 1}
        onHover={setActive}
        onSelect={() => onView(SAMPLE_EV)}
      />
      <Sidenote
        index={1}
        evidence={SAMPLE_EV}
        active={active === 1}
        onHover={setActive}
        onViewInPaper={onView}
      />
    </div>
  );
}

describe("Phase 3/4 design-system components", () => {
  it("links reference numeral hover/focus state to its sidenote", async () => {
    const user = userEvent.setup();
    const onView = vi.fn();
    render(<LinkedSidenoteHarness onView={onView} />);

    const numeral = screen.getByRole("button", { name: /evidence reference 1/i });
    const sidenote = screen.getByLabelText("Sidenote 1");

    expect(numeral).toHaveAttribute("data-active", "false");
    expect(sidenote).toHaveAttribute("data-active", "false");

    await user.hover(numeral);
    expect(numeral).toHaveAttribute("data-active", "true");
    expect(sidenote).toHaveAttribute("data-active", "true");

    await user.unhover(numeral);
    expect(sidenote).toHaveAttribute("data-active", "false");

    await user.click(within(sidenote).getByRole("button", { name: /view in paper/i }));
    expect(onView).toHaveBeenCalledWith(SAMPLE_EV);
  });

  it("renders distinct provenance marks and legend", () => {
    render(
      <>
        <ProvenanceLegend />
        <ProvenanceMark provenance="published" />
        <ProvenanceMark provenance="ai_suggested" />
      </>,
    );
    expect(screen.getAllByText("Published").length).toBeGreaterThanOrEqual(2);
    expect(screen.getAllByText("AI suggested").length).toBeGreaterThanOrEqual(2);
    expect(screen.getByText(/inferred or synthesised/i)).toHaveClass("rb-ai-text");
  });

  it("renders em-dash for not_reported cells and reference numerals for found cells in ComparisonMatrix", () => {
    const onSelect = vi.fn();
    const rows = [
      {
        paperId: "p-1",
        title: "Attention Is All You Need",
        cells: {
          architecture: {
            status: "found",
            value: "6-layer Transformer",
            evidence: [SAMPLE_EV],
          } as ExtractedField,
          memory_gb: {
            status: "not_reported",
            value: null,
            evidence: [],
          } as ExtractedField,
        },
      },
    ];
    render(
      <ComparisonMatrix
        aspects={["architecture", "memory_gb"]}
        rows={rows}
        onSelectEvidence={onSelect}
      />,
    );

    expect(screen.getByText("6-layer Transformer")).toBeInTheDocument();
    expect(screen.getByLabelText("Not reported")).toHaveTextContent("—");
    expect(screen.getByRole("button", { name: /evidence reference 1/i })).toBeInTheDocument();
  });

  it("applies reduced-motion attribute to documentElement when enabled", async () => {
    const user = userEvent.setup();
    function MotionToggle() {
      const { reducedMotion, setReducedMotion } = useSettings();
      return (
        <button type="button" onClick={() => setReducedMotion(!reducedMotion)}>
          Toggle motion ({String(reducedMotion)})
        </button>
      );
    }
    render(
      <SettingsProvider>
        <MotionToggle />
      </SettingsProvider>,
    );
    expect(document.documentElement.dataset.reducedMotion).toBe("false");
    await user.click(screen.getByRole("button", { name: /toggle motion/i }));
    expect(document.documentElement.dataset.reducedMotion).toBe("true");
  });
});
