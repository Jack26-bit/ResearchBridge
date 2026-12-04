import type { FutureScopeItem, PaperOut } from "../../../shared/api/types";
import { futureScopeLabel } from "../../../shared/lib/format";

function identifierLine(paper: PaperOut): string | null {
  if (paper.arxiv_id) {
    return `arXiv: ${paper.arxiv_id}`;
  }
  if (paper.doi) {
    return `DOI: ${paper.doi}`;
  }
  if (paper.url) {
    return `URL: ${paper.url}`;
  }
  return null;
}

export function buildFutureScopePrompt(paper: PaperOut, items: FutureScopeItem[]): string {
  const identifier = identifierLine(paper);
  const lines: string[] = [
    "Use the ResearchBridge MCP server for this task. Work only from verified evidence.",
    "",
    `Paper: ${paper.title}`,
    `Paper id: ${paper.id}`,
  ];
  if (identifier) {
    lines.push(identifier);
  }
  if (paper.year) {
    lines.push(`Year: ${paper.year}`);
  }

  lines.push(
    "",
    "Do this:",
    `1. Call extract_future_scope with paper_id="${paper.id}" and include_limitations=true to refresh the verified future scope.`,
    "2. Call find_research_gaps with this paper id plus any related papers I name, to merge gaps across the set.",
    "3. Call suggest_improvements with my project summary and only the files I explicitly allow. Link every suggestion to paper evidence.",
    "",
    "Future scope already extracted in the extension:",
  );

  if (items.length === 0) {
    lines.push("- No verified future-work, limitation or open-problem statement was found.");
  } else {
    for (const item of items) {
      const first = item.evidence[0];
      const location = first
        ? ` (${first.section}${first.page !== null && first.page !== undefined ? `, page ${first.page}` : ""})`
        : "";
      lines.push(
        `- [${futureScopeLabel(item.type)} · ${item.confidence} confidence] ${item.text}${location}`,
      );
    }
  }

  lines.push(
    "",
    "Rules:",
    "- Use only the retrieved passages. Do not add outside knowledge.",
    "- Keep the published / AI-suggested provenance tags and cite the evidence for every claim.",
    "- If the passages do not answer something, say not_reported instead of inventing an answer.",
    "- Never guess a repository or a result.",
    "",
    `Start by confirming that the paper ${paper.id} is in the ResearchBridge library (library://papers).`,
  );

  return lines.join("\n");
}
