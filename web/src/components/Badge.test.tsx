import { render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import { Badge, ConfidenceBadge, ProvenanceBadge, StatusBadge } from "./Badge";

describe("Badge", () => {
  it("labels published provenance with a distinct style and explanation", () => {
    render(<ProvenanceBadge provenance="published" />);
    const badge = screen.getByText("Published");
    expect(badge).toHaveClass("badge", "badge--published");
    expect(badge.getAttribute("title")).toContain("paper");
  });

  it("labels ai_suggested provenance and tells the reader to verify it", () => {
    render(<ProvenanceBadge provenance="ai_suggested" />);
    const badge = screen.getByText("AI suggested");
    expect(badge).toHaveClass("badge", "badge--ai");
    expect(badge.getAttribute("title")).toContain("verify");
  });

  it("uses text labels for field status and confidence, not colour alone", () => {
    render(
      <>
        <StatusBadge status="not_reported" />
        <ConfidenceBadge confidence="low" />
      </>,
    );
    expect(screen.getByText("Not reported")).toBeInTheDocument();
    expect(screen.getByText("Low confidence")).toBeInTheDocument();
  });

  it("supports custom tones for source labels", () => {
    render(<Badge tone="info">arXiv</Badge>);
    expect(screen.getByText("arXiv")).toHaveClass("badge--info");
  });
});
