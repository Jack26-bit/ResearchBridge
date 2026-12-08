import { humanize } from "../../lib/format";
import { WarningNote } from "./WarningNote";

export interface RailSection {
  id: string;
  name: string;
  page_start: number | null;
  page_end: number | null;
}

export function SectionRail({
  sections,
  activeId,
  onSelect,
  lowConfidenceWarning,
}: {
  sections: RailSection[];
  activeId?: string;
  onSelect: (id: string) => void;
  lowConfidenceWarning?: string | null;
}) {
  return (
    <nav aria-label="Paper sections" style={{ display: "flex", flexDirection: "column", gap: 6 }}>
      <div className="rb-small-caps muted" style={{ marginBottom: 4 }}>
        Sections
      </div>
      {lowConfidenceWarning ? (
        <WarningNote code="LOW_CONFIDENCE">{lowConfidenceWarning}</WarningNote>
      ) : null}
      {sections.map((section) => {
        const isActive = section.id === activeId;
        const pageRange =
          section.page_start !== null
            ? section.page_end && section.page_end !== section.page_start
              ? `p. ${section.page_start}–${section.page_end}`
              : `p. ${section.page_start}`
            : "";
        return (
          <button
            key={section.id}
            type="button"
            onClick={() => onSelect(section.id)}
            style={{
              display: "flex",
              justifyContent: "space-between",
              alignItems: "baseline",
              gap: 8,
              padding: "6px 8px",
              border: "none",
              borderLeft: isActive ? "2px solid var(--oxblood)" : "2px solid transparent",
              background: isActive ? "var(--surface)" : "transparent",
              color: isActive ? "var(--ink)" : "var(--graphite)",
              fontFamily: "var(--font-ui)",
              fontSize: 13,
              textAlign: "left",
              cursor: "pointer",
            }}
          >
            <span>{humanize(section.name)}</span>
            {pageRange ? (
              <span className="rb-mono muted" style={{ fontSize: 11 }}>
                {pageRange}
              </span>
            ) : null}
          </button>
        );
      })}
    </nav>
  );
}
