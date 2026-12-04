import type { PaperOut, WarningMessage } from "../../../../shared/api/types";
import {
  AccessBadge,
  Badge,
  SourceBadge,
} from "../../../../shared/components/Badge";
import { WarningList } from "../../../../shared/components/WarningList";
import { formatAuthors, humanize } from "../../../../shared/lib/format";
import type { ActiveContextResult } from "../../shared/protocol";
import type { ApiError } from "../api";
import { EmptyState, ErrorState, InlineNotice, LoadingState } from "./States";

function paperLink(paper: PaperOut | null, detectedPageUrl: string): string | null {
  if (paper?.url) {
    return paper.url;
  }
  if (paper?.doi) {
    return `https://doi.org/${paper.doi}`;
  }
  if (paper?.arxiv_id) {
    return `https://arxiv.org/abs/${paper.arxiv_id}`;
  }
  return detectedPageUrl || null;
}

function pdfLink(paper: PaperOut | null, detectedPdfUrl?: string): string | null {
  return paper?.pdf_url ?? detectedPdfUrl ?? null;
}

function identifierLabel(context: ActiveContextResult): string | null {
  const detected = context.detected;
  if (!detected) {
    return null;
  }
  if (detected.arxivId) {
    return `arXiv:${detected.arxivId}`;
  }
  if (detected.doi) {
    return `DOI:${detected.doi}`;
  }
  if (detected.title) {
    return "Exact-title match";
  }
  return null;
}

export function PaperCard({
  context,
  contextLoading,
  contextError,
  paper,
  paperLoading,
  paperError,
  warnings,
  saveState,
  saveError,
  notice,
  onRefresh,
  onLoad,
  onSave,
  onCompare,
  onOpenSettings,
}: {
  context: ActiveContextResult | null;
  contextLoading: boolean;
  contextError: string | null;
  paper: PaperOut | null;
  paperLoading: boolean;
  paperError: ApiError | null;
  warnings: WarningMessage[];
  saveState: "idle" | "saving" | "saved";
  saveError: ApiError | null;
  notice: { tone: "success" | "warning" | "danger"; message: string } | null;
  onRefresh: () => void;
  onLoad: () => void;
  onSave: () => void;
  onCompare: () => void;
  onOpenSettings: () => void;
}) {
  if (contextLoading) {
    return <LoadingState label="Detecting the paper on this page…" />;
  }

  if (contextError) {
    return (
      <div className="paper-card">
        <ErrorState
          error={new Error(contextError)}
          title="The page could not be read"
          onRetry={onRefresh}
          onOpenSettings={onOpenSettings}
          compact
        />
      </div>
    );
  }

  const detected = context?.detected;
  if (!detected) {
    return (
      <div className="paper-card">
        <EmptyState title="No paper detected">
          Open a paper on arXiv, a DOI page, Semantic Scholar, OpenReview or a publisher page
          with citation metadata.
        </EmptyState>
      </div>
    );
  }

  if (!detected.supported) {
    return (
      <div className="paper-card">
        <EmptyState
          title="Unsupported page"
          action={
            <button type="button" className="button button--secondary" onClick={onRefresh}>
              Check again
            </button>
          }
        >
          {detected.reason ??
            "This page has no arXiv id, DOI or citation metadata. Nothing was sent to the API."}
        </EmptyState>
      </div>
    );
  }

  const title = paper?.title ?? detected.title ?? detected.pageTitle;
  const authors = paper ? formatAuthors(paper.authors) : detected.authors?.join(", ") ?? null;
  const year = paper?.year ?? detected.year;
  const venue = paper?.venue ?? detected.venue;
  const link = paperLink(paper, detected.pageUrl);
  const pdf = pdfLink(paper, detected.pdfUrl);
  const identifier = identifierLabel(context);

  return (
    <section className="paper-card" aria-labelledby="detected-paper-title">
      <div className="paper-card__badges">
        <SourceBadge source={paper?.source ?? detected.source} />
        {paper ? <AccessBadge status={paper.access_status} /> : null}
        {paper?.license ? <Badge tone="neutral">{humanize(paper.license)}</Badge> : null}
        {identifier ? <Badge tone="info">{identifier}</Badge> : null}
        {paper ? <Badge tone="neutral">Paper id {paper.id.slice(0, 8)}</Badge> : null}
        {saveState === "saved" ? <Badge tone="success">Saved</Badge> : null}
      </div>

      <h2 id="detected-paper-title" className="paper-card__title">
        {title}
      </h2>

      <p className="paper-card__meta">
        {authors ? <span>{authors}</span> : <span>Authors not reported</span>}
        {year ? <span>{year}</span> : null}
        {venue ? <span>{venue}</span> : null}
      </p>

      <div className="paper-card__links">
        {link ? (
          <a href={link} target="_blank" rel="noreferrer noopener">
            Paper page ↗
          </a>
        ) : null}
        {pdf ? (
          <a href={pdf} target="_blank" rel="noreferrer noopener">
            PDF ↗
          </a>
        ) : null}
      </div>

      <div className="paper-card__actions">
        {!paper ? (
          <button
            type="button"
            className="button button--primary button--small"
            onClick={onLoad}
            disabled={paperLoading}
          >
            {paperLoading ? "Loading…" : "Load paper"}
          </button>
        ) : null}
        <button
          type="button"
          className="button button--secondary button--small"
          onClick={onSave}
          disabled={saveState === "saving"}
        >
          {saveState === "saving" ? "Saving…" : "Save to library"}
        </button>
        {paper ? (
          <button
            type="button"
            className="button button--ghost button--small"
            onClick={onCompare}
          >
            Add to compare
          </button>
        ) : null}
        <button
          type="button"
          className="button button--ghost button--small"
          onClick={onRefresh}
        >
          Refresh detection
        </button>
      </div>

      {paperLoading ? <LoadingState label="Resolving the paper with the API…" compact /> : null}

      {paperError ? (
        <ErrorState
          error={paperError}
          title="The paper could not be loaded"
          onRetry={onLoad}
          onOpenSettings={onOpenSettings}
          compact
        />
      ) : null}

      {saveError ? (
        <ErrorState error={saveError} title="The paper could not be saved" compact />
      ) : null}

      <WarningList warnings={warnings} />

      {notice ? <InlineNotice tone={notice.tone}>{notice.message}</InlineNotice> : null}
      {saveState === "saved" && !notice ? (
        <InlineNotice tone="success">
          Saved to your ResearchBridge library. It is available to the MCP server immediately.
        </InlineNotice>
      ) : null}

      {!paper && !paperLoading ? (
        <p className="hint">
          Detection is local. The page URL is sent to your API only when you click Load, Save,
          Ask or another action.
        </p>
      ) : null}
    </section>
  );
}
