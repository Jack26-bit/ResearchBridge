import { render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it } from "vitest";
import type { Evidence } from "../api/types";
import { EvidenceList } from "./Evidence";

const sample: Evidence = {
  paper_id: "paper-1",
  chunk_id: "chunk-12345678",
  section: "Results",
  page: 7,
  excerpt: "Accuracy improves by 4.2 points over the strongest baseline.",
  provenance: "published",
  confidence: "high",
};

describe("EvidenceList", () => {
  it("reveals the section, page, excerpt and source link on click", async () => {
    const user = userEvent.setup();
    render(
      <EvidenceList
        evidence={[sample]}
        sources={[
          {
            paper_id: "paper-1",
            title: "Example paper",
            url: "https://example.org/paper",
          },
        ]}
      />,
    );

    const trigger = screen.getByRole("button", { name: /evidence/i });
    expect(trigger).toHaveAttribute("aria-expanded", "false");

    await user.click(trigger);

    expect(trigger).toHaveAttribute("aria-expanded", "true");
    const panel = document.getElementById(trigger.getAttribute("aria-controls") ?? "");
    expect(panel).not.toBeNull();
    if (!panel) {
      return;
    }

    expect(within(panel).getByText(/Results/)).toBeInTheDocument();
    expect(within(panel).getByText(/page 7/i)).toBeInTheDocument();
    expect(within(panel).getByText(/Accuracy improves/)).toBeInTheDocument();
    expect(within(panel).getByText("High confidence")).toBeInTheDocument();
    expect(within(panel).getByText("Published")).toBeInTheDocument();

    const link = within(panel).getByRole("link", { name: /view source/i });
    expect(link).toHaveAttribute("href", "https://example.org/paper");
    expect(link).toHaveAttribute("target", "_blank");
  });

  it("collapses the panel on a second click", async () => {
    const user = userEvent.setup();
    render(<EvidenceList evidence={[sample]} />);
    const trigger = screen.getByRole("button", { name: /evidence/i });

    await user.click(trigger);
    expect(trigger).toHaveAttribute("aria-expanded", "true");

    await user.click(trigger);
    expect(trigger).toHaveAttribute("aria-expanded", "false");
  });

  it("shows a clear fallback when no evidence is available", () => {
    render(<EvidenceList evidence={[]} />);
    expect(screen.getByText(/no evidence available/i)).toBeInTheDocument();
  });
});
