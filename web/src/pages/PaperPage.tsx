import { useEffect, useState } from "react";
import { Link, useParams } from "react-router-dom";
import { ApiError, asApiError, getPaper, getSections, saveToLibrary } from "../api/client";
import type { Evidence, PaperOut, SectionOut, SourceRef, WarningMessage } from "../api/types";
import { useCompare } from "../compare/CompareContext";
import { AccessBadge, Badge, SourceBadge } from "../components/Badge";
import { Button } from "../components/ui/Button";
import { ProvenanceLegend } from "../components/ui/ProvenanceMark";
import { RadixTabs } from "../components/ui/RadixTabs";
import { SectionRail } from "../components/ui/SectionRail";
import { Sidenote, SidenoteSheet } from "../components/ui/Sidenote";
import { Skeleton } from "../components/ui/Skeleton";
import { SourceDrawer } from "../components/ui/SourceDrawer";
import { WarningNote } from "../components/ui/WarningNote";
import { useAsync } from "../hooks/useAsync";
import { formatAuthors, humanize } from "../lib/format";
import { AskTab } from "./paper/AskTab";
import { CitationsTab } from "./paper/CitationsTab";
import { CodeTab } from "./paper/CodeTab";
import { EquationsTab } from "./paper/EquationsTab";
import { ExtractionPanel } from "./paper/ExtractionPanel";
import { FutureScopeTab } from "./paper/FutureScopeTab";
import { SummaryTab } from "./paper/SummaryTab";

function PaperView({
  paper,
  sources,
  warnings,
}: {
  paper: PaperOut;
  sources: SourceRef[];
  warnings: WarningMessage[];
}) {
  const [activeTab, setActiveTab] = useState("summary");
  const [saveState, setSaveState] = useState<"idle" | "saving" | "saved" | "error">("idle");
  const [saveError, setSaveError] = useState<string | null>(null);
  const [sections, setSections] = useState<SectionOut[]>([]);
  const [activeSectionId, setActiveSectionId] = useState<string | undefined>(undefined);
  const [drawerEvidence, setDrawerEvidence] = useState<Evidence | null>(null);
  const [sheetState, setSheetState] = useState<{ index: number; evidence: Evidence } | null>(null);
  const [activeRef, setActiveRef] = useState<number | null>(null);
  const compare = useCompare();
  const inCompare = compare.has(paper.id);

  useEffect(() => {
    const controller = new AbortController();
    getSections(paper.id, controller.signal)
      .then(({ envelope }) => {
        const list = envelope.data?.sections ?? [];
        setSections(list);
        if (list[0]) setActiveSectionId(list[0].id);
      })
      .catch(() => {
        setSections([]);
      });
    return () => controller.abort();
  }, [paper.id]);

  async function handleSave() {
    setSaveState("saving");
    setSaveError(null);
    try {
      await saveToLibrary(paper.id, "paper");
      setSaveState("saved");
    } catch (caught) {
      setSaveState("error");
      setSaveError(asApiError(caught).message);
    }
  }

  const callNumber = paper.arxiv_id
    ? `arXiv:${paper.arxiv_id}`
    : paper.doi
      ? `doi:${paper.doi}`
      : paper.id.slice(0, 8);

  const lowConfWarning =
    sections.length > 0 && sections.every((s) => s.name === "other" || s.name === "abstract")
      ? "Heuristic section detection fell back to a single body block."
      : null;

  const sampleSidenotes: Evidence[] = paper.abstract
    ? [
        {
          paper_id: paper.id,
          chunk_id: sections[0]?.id ?? paper.id,
          section: "abstract",
          page: 1,
          excerpt: paper.abstract.slice(0, 220),
          provenance: "published",
          confidence: "high",
        },
      ]
    : [];

  const selectedSection = sections.find((s) => s.id === activeSectionId);

  return (
    <div className="rb-stack rb-stack--lg">
      <div>
        <Link to="/search" className="rb-small-caps" style={{ color: "var(--oxblood)", textDecoration: "none" }}>
          ← Back to search
        </Link>
      </div>

      <header style={{ borderBottom: "1px solid var(--rule)", paddingBottom: 20 }}>
        <div className="rb-row" style={{ justifyContent: "space-between", marginBottom: 8 }}>
          <div className="badge-row">
            <SourceBadge source={paper.source} />
            <AccessBadge status={paper.access_status} />
            {paper.license ? <Badge tone="neutral">{humanize(paper.license)}</Badge> : null}
          </div>
          <span className="rb-mono muted" style={{ fontSize: 12 }}>
            {callNumber}
          </span>
        </div>

        <h1 style={{ fontFamily: "var(--font-reading)", fontSize: "clamp(1.75rem, 3vw, 2.35rem)", margin: "0 0 8px", lineHeight: 1.2 }}>
          {paper.title}
        </h1>
        <p className="muted" style={{ margin: "0 0 4px", fontSize: 15 }}>
          {formatAuthors(paper.authors)}
        </p>
        <p className="muted" style={{ margin: "0 0 14px", fontSize: 13.5 }}>
          {[paper.year, paper.venue].filter(Boolean).join(" · ") || "Year and venue not reported"}
        </p>

        <div className="rb-row">
          <Button
            variant="primary"
            size="sm"
            onClick={() => void handleSave()}
            disabled={saveState === "saving" || saveState === "saved"}
          >
            {saveState === "saving" ? "Saving…" : saveState === "saved" ? "Saved to library" : "Save to library"}
          </Button>
          <Button
            variant="secondary"
            size="sm"
            onClick={() =>
              compare.toggle({ paper_id: paper.id, title: paper.title, year: paper.year })
            }
          >
            {inCompare ? "In compare" : "Add to compare"}
          </Button>
          {paper.url ? (
            <a href={paper.url} target="_blank" rel="noreferrer noopener" className="rb-btn rb-btn--quiet rb-btn--sm">
              Original source
            </a>
          ) : null}
        </div>
      </header>

      {warnings.map((w, i) => (
        <WarningNote key={`${w.code}-${i}`} code={w.code}>
          {w.message}
        </WarningNote>
      ))}

      {paper.access_status === "abstract_only" ? (
        <WarningNote code="ABSTRACT_ONLY">
          Only the abstract is available for this paper. Upload the PDF in Library to index full text.
        </WarningNote>
      ) : null}

      {saveError ? (
        <WarningNote code="SAVE_ERROR" tone="danger">
          {saveError}
        </WarningNote>
      ) : null}

      <div className="rb-paper-layout">
        <div className="rb-rail-col">
          <SectionRail
            sections={sections.map((s) => ({
              id: s.id,
              name: s.name,
              page_start: s.page_start ?? null,
              page_end: s.page_end ?? null,
            }))}
            activeId={activeSectionId}
            onSelect={(sid) => {
              setActiveSectionId(sid);
              const sec = sections.find((x) => x.id === sid);
              if (sec) {
                setDrawerEvidence({
                  paper_id: paper.id,
                  chunk_id: sec.id,
                  section: sec.name,
                  page: sec.page_start ?? null,
                  excerpt: sec.text.slice(0, 260),
                  provenance: "published",
                  confidence: "high",
                });
              }
            }}
            lowConfidenceWarning={lowConfWarning}
          />
        </div>

        <div>
          <ProvenanceLegend />
          <RadixTabs
            value={activeTab}
            onValueChange={setActiveTab}
            items={[
              { id: "summary", label: "Summary", content: <SummaryTab paper={paper} sources={sources} /> },
              {
                id: "methodology",
                label: "Methodology",
                content: <ExtractionPanel paper={paper} sources={sources} kind="methodology" />,
              },
              {
                id: "results",
                label: "Results",
                content: <ExtractionPanel paper={paper} sources={sources} kind="results" />,
              },
              { id: "future-scope", label: "Future scope", content: <FutureScopeTab paper={paper} sources={sources} /> },
              { id: "ask", label: "Ask", content: <AskTab paper={paper} sources={sources} /> },
              { id: "citations", label: "Citations", content: <CitationsTab paper={paper} /> },
              { id: "code", label: "Code", content: <CodeTab paper={paper} /> },
              {
                id: "equations",
                label: "Equations",
                content: <EquationsTab paper={paper} onSelectEvidence={(ev) => setDrawerEvidence(ev)} />,
              },
            ]}
          />
        </div>

        <div className="rb-marginalia-col rb-stack">
          <div className="rb-small-caps muted">Marginalia</div>
          {sampleSidenotes.map((ev, idx) => (
            <Sidenote
              key={idx}
              index={idx + 1}
              evidence={ev}
              active={activeRef === idx + 1}
              onHover={setActiveRef}
              onViewInPaper={(clicked) => setDrawerEvidence(clicked)}
            />
          ))}
        </div>
      </div>

      <SourceDrawer
        open={Boolean(drawerEvidence)}
        onOpenChange={(open) => {
          if (!open) setDrawerEvidence(null);
        }}
        evidence={drawerEvidence}
        passageText={selectedSection?.text}
        paperTitle={paper.title}
        sourceUrl={paper.url}
      />

      <SidenoteSheet
        open={Boolean(sheetState)}
        onOpenChange={(open) => {
          if (!open) setSheetState(null);
        }}
        index={sheetState?.index ?? null}
        evidence={sheetState?.evidence ?? null}
        onViewInPaper={(ev) => setDrawerEvidence(ev)}
      />
    </div>
  );
}

export function PaperPage() {
  const { id } = useParams<{ id: string }>();
  const state = useAsync(
    async (signal) => {
      const { envelope } = await getPaper(id ?? "", signal);
      if (!envelope.data) {
        throw new ApiError("Paper not found.", { code: "NOT_FOUND" });
      }
      return { paper: envelope.data, sources: envelope.sources, warnings: envelope.warnings };
    },
    [id],
    { enabled: Boolean(id) },
  );

  if (!id) {
    return (
      <WarningNote code="INVALID_INPUT" tone="danger">
        No paper id was provided.
      </WarningNote>
    );
  }
  if (state.loading) {
    return (
      <div className="rb-stack">
        <Skeleton height={44} width="65%" />
        <Skeleton height={220} />
      </div>
    );
  }
  if (state.error || !state.data) {
    return (
      <WarningNote code={state.error?.code ?? "NOT_FOUND"} tone="danger">
        {state.error?.message ?? "This paper could not be loaded."}
      </WarningNote>
    );
  }

  return (
    <PaperView
      paper={state.data.paper}
      sources={state.data.sources}
      warnings={state.data.warnings}
    />
  );
}
