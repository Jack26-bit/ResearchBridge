import type { ReactNode } from "react";
import type { PaperOut } from "../../api/types";
import { formatAuthors, humanize } from "../../lib/format";

export function CatalogueCard({
  paper,
  ingestionProgress = 100,
  actions,
  onOpen,
}: {
  paper: PaperOut;
  ingestionProgress?: number;
  actions?: ReactNode;
  onOpen?: () => void;
}) {
  const callNumber = paper.arxiv_id
    ? `arXiv:${paper.arxiv_id}`
    : paper.doi
      ? `doi:${paper.doi}`
      : paper.id.slice(0, 8);

  return (
    <article className="rb-catalogue-card">
      <div className="rb-catalogue-card__top">
        <span className="rb-small-caps muted">
          {humanize(paper.access_status)}
          {paper.license ? ` · ${humanize(paper.license)}` : ""}
        </span>
        <span className="rb-catalogue-card__callnum">{callNumber}</span>
      </div>

      <h3 className="rb-catalogue-card__title">
        {onOpen ? (
          <a
            href={`/papers/${paper.id}`}
            onClick={(e) => {
              e.preventDefault();
              onOpen();
            }}
            style={{ color: "inherit", textDecoration: "none" }}
          >
            {paper.title}
          </a>
        ) : (
          paper.title
        )}
      </h3>

      <p className="muted" style={{ margin: 0, fontSize: 14 }}>
        {formatAuthors(paper.authors)}
        {paper.year ? ` · ${paper.year}` : ""}
        {paper.venue ? ` · ${paper.venue}` : ""}
      </p>

      {actions ? <div style={{ marginTop: 6, display: "flex", gap: 8 }}>{actions}</div> : null}

      <div className="rb-catalogue-card__rule" aria-hidden="true">
        <div
          className="rb-catalogue-card__rule-fill"
          style={{ width: `${Math.max(0, Math.min(100, ingestionProgress))}%` }}
        />
      </div>
    </article>
  );
}
