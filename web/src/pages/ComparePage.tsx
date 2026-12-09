import { useState, type FormEvent } from "react";
import { Link } from "react-router-dom";
import {
  ApiError,
  asApiError,
  comparePapers,
  getLibrary,
  getResearchGaps,
  withIngestion,
} from "../api/client";
import type {
  CompareMatrix,
  Evidence,
  FutureScopeType,
  ResearchGap,
  WarningMessage,
} from "../api/types";
import { useCompare } from "../compare/CompareContext";
import { Button } from "../components/ui/Button";
import { ComparisonMatrix, type MatrixRow } from "../components/ui/ComparisonMatrix";
import { EmptyState } from "../components/ui/EmptyState";
import { Input } from "../components/ui/Input";
import { ProvenanceLegend, ProvenanceMark } from "../components/ui/ProvenanceMark";
import { ReferenceNumeral } from "../components/ui/Sidenote";
import { Skeleton } from "../components/ui/Skeleton";
import { SourceDrawer } from "../components/ui/SourceDrawer";
import { WarningNote } from "../components/ui/WarningNote";
import { useAsync } from "../hooks/useAsync";
import { futureScopeLabel } from "../lib/format";

const DEFAULT_ASPECTS = ["architecture", "dataset", "metrics", "results", "limitations"];
const TYPE_ORDER: FutureScopeType[] = ["explicit_future_work", "limitation", "open_problem"];

export function ComparePage() {
  const compare = useCompare();
  const library = useAsync(async (signal) => {
    const { envelope } = await getLibrary(signal);
    return envelope.data?.items ?? [];
  }, []);

  const [aspectsText, setAspectsText] = useState(DEFAULT_ASPECTS.join(", "));
  const [matrix, setMatrix] = useState<CompareMatrix | null>(null);
  const [gaps, setGaps] = useState<ResearchGap[]>([]);
  const [warnings, setWarnings] = useState<WarningMessage[]>([]);
  const [paperTitles, setPaperTitles] = useState<Record<string, string>>({});
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [drawerEvidence, setDrawerEvidence] = useState<Evidence | null>(null);
  const [drawerTitle, setDrawerTitle] = useState<string | undefined>(undefined);

  async function handleCompare(event: FormEvent) {
    event.preventDefault();
    if (compare.items.length < 2) {
      setError("Select between 2 and 6 papers to compare.");
      return;
    }
    setLoading(true);
    setError(null);
    setWarnings([]);
    const aspects = aspectsText
      .split(",")
      .map((s) => s.trim())
      .filter(Boolean);
    const ids = compare.items.map((item) => item.paper_id);
    const titlesMap: Record<string, string> = {};
    for (const item of compare.items) {
      titlesMap[item.paper_id] = item.title;
    }
    setPaperTitles(titlesMap);

    try {
      const [{ envelope }, gapsRes] = await Promise.all([
        withIngestion(() =>
          comparePapers(ids, aspects.length > 0 ? aspects : DEFAULT_ASPECTS),
        ),
        getResearchGaps({ paperIds: ids, maxItems: 12 }).catch(() => null),
      ]);
      if (!envelope.data) {
        throw new ApiError("Comparison returned no matrix.", { code: "BAD_RESPONSE" });
      }
      setMatrix(envelope.data);
      setWarnings(envelope.warnings);
      setGaps(gapsRes?.envelope.data?.gaps ?? []);
    } catch (caught) {
      setError(asApiError(caught).message);
    } finally {
      setLoading(false);
    }
  }

  const rows: MatrixRow[] = matrix
    ? matrix.papers.map((paperId) => ({
        paperId,
        title: paperTitles[paperId] ?? paperId.slice(0, 8),
        cells: matrix.cells[paperId] ?? {},
      }))
    : [];

  const groupedGaps = TYPE_ORDER.map((type) => ({
    type,
    items: gaps.filter((g) => g.type === type),
  })).filter((g) => g.items.length > 0);

  return (
    <div className="rb-stack rb-stack--lg">
      <header style={{ borderBottom: "1px solid var(--rule)", paddingBottom: 16 }}>
        <div className="rb-small-caps muted">Comparative Analysis</div>
        <h1 className="rb-display" style={{ fontSize: "clamp(2rem, 3.5vw, 2.75rem)" }}>
          Compare papers
        </h1>
        <p className="rb-reading muted" style={{ margin: "8px 0 0" }}>
          Pick 2–6 papers to build a journal-style matrix with evidence per cell and a merged
          future-scope view.
        </p>
      </header>

      <section
        style={{
          background: "var(--surface)",
          border: "1px solid var(--rule)",
          borderRadius: "var(--radius-paper)",
          padding: 20,
        }}
      >
        <form onSubmit={handleCompare} className="rb-stack">
          <div>
            <div className="rb-small-caps muted" style={{ marginBottom: 8 }}>
              Selected ({compare.items.length}/{compare.max})
            </div>
            {compare.items.length > 0 ? (
              <div className="rb-row" style={{ marginBottom: 10 }}>
                {compare.items.map((item) => (
                  <Button
                    key={item.paper_id}
                    variant="secondary"
                    size="sm"
                    onClick={() => compare.remove(item.paper_id)}
                    title="Remove from compare"
                  >
                    {item.title} ×
                  </Button>
                ))}
              </div>
            ) : null}

            {(library.data ?? []).length > 0 ? (
              <details>
                <summary className="rb-small-caps" style={{ cursor: "pointer" }}>
                  Pick from your library
                </summary>
                <div className="rb-stack" style={{ gap: 6, marginTop: 8, maxHeight: 180, overflowY: "auto" }}>
                  {(library.data ?? []).map((item) => {
                    const checked = compare.has(item.paper.id);
                    return (
                      <label key={item.paper.id} className="rb-row" style={{ gap: 8, fontSize: 14, cursor: "pointer" }}>
                        <input
                          type="checkbox"
                          checked={checked}
                          onChange={() =>
                            compare.toggle({
                              paper_id: item.paper.id,
                              title: item.paper.title,
                              year: item.paper.year,
                            })
                          }
                        />
                        <span>{item.paper.title}</span>
                      </label>
                    );
                  })}
                </div>
              </details>
            ) : null}
          </div>

          <div className="rb-row" style={{ alignItems: "flex-end" }}>
            <div style={{ flex: 1, minWidth: 260 }}>
              <label htmlFor="compare-aspects" className="rb-small-caps" style={{ display: "block", marginBottom: 6 }}>
                Aspects (comma-separated)
              </label>
              <Input
                id="compare-aspects"
                value={aspectsText}
                onChange={(e) => setAspectsText(e.target.value)}
              />
            </div>
            <Button variant="primary" type="submit" disabled={loading || compare.items.length < 2}>
              {loading ? "Comparing…" : "Run comparison"}
            </Button>
          </div>
        </form>
      </section>

      {error ? (
        <WarningNote code="COMPARE_ERROR" tone="danger">
          {error}
        </WarningNote>
      ) : null}

      {warnings.map((w, idx) => (
        <WarningNote key={`${w.code}-${idx}`} code={w.code}>
          {w.message}
        </WarningNote>
      ))}

      {loading ? (
        <div className="rb-stack">
          <Skeleton height={180} />
          <Skeleton height={90} />
        </div>
      ) : null}

      {!loading && !matrix && compare.items.length < 2 ? (
        <EmptyState
          title="Select at least 2 papers"
          description="Add papers from Search or your Library to compare their methods, datasets, metrics, and limitations."
          action={
            <Link to="/library" className="rb-btn rb-btn--primary rb-btn--sm">
              Open library
            </Link>
          }
        />
      ) : null}

      {!loading && matrix ? (
        <div className="rb-stack rb-stack--lg">
          <ProvenanceLegend />

          <ComparisonMatrix
            aspects={matrix.aspects}
            rows={rows}
            onSelectEvidence={(ev, title) => {
              setDrawerTitle(title);
              setDrawerEvidence(ev);
            }}
          />

          <section
            style={{
              background: "var(--surface)",
              borderLeft: "2px solid var(--oxblood)",
              padding: "16px 20px",
            }}
          >
            <div className="rb-row" style={{ justifyContent: "space-between", marginBottom: 8 }}>
              <h2 className="rb-small-caps" style={{ margin: 0 }}>
                Key differences
              </h2>
              <ProvenanceMark provenance={matrix.summary_provenance} />
            </div>
            <p className="rb-reading rb-ai-text" style={{ margin: 0, fontSize: 17 }}>
              {matrix.summary}
              {matrix.summary_evidence.map((ev, idx) => (
                <ReferenceNumeral
                  key={`${ev.chunk_id}-${idx}`}
                  index={idx + 1}
                  onSelect={() => {
                    setDrawerTitle(paperTitles[ev.paper_id]);
                    setDrawerEvidence(ev);
                  }}
                />
              ))}
            </p>
          </section>

          {groupedGaps.length > 0 ? (
            <section className="rb-stack">
              <h2 style={{ fontFamily: "var(--font-reading)", fontSize: 22, margin: 0 }}>
                Merged future scope
              </h2>
              {groupedGaps.map((group) => (
                <div key={group.type} className="rb-stack" style={{ gap: 10 }}>
                  <div className="rb-small-caps muted">{futureScopeLabel(group.type)}</div>
                  {group.items.map((gap, idx) => (
                    <article
                      key={`${gap.paper_id}-${idx}`}
                      style={{
                        background: "var(--surface)",
                        border: "1px solid var(--rule)",
                        borderRadius: "var(--radius-paper)",
                        padding: 14,
                      }}
                    >
                      <div className="rb-row" style={{ justifyContent: "space-between", marginBottom: 6 }}>
                        <span className="rb-small-caps muted">
                          {gap.paper_title} · Confidence: {gap.confidence}
                        </span>
                        <ProvenanceMark provenance={gap.provenance} />
                      </div>
                      <p className="rb-reading" style={{ margin: 0, fontSize: 16 }}>
                        {gap.text}
                        {gap.evidence[0] ? (
                          <ReferenceNumeral
                            index={idx + 1}
                            onSelect={() => {
                              setDrawerTitle(gap.paper_title);
                              setDrawerEvidence(gap.evidence[0]);
                            }}
                          />
                        ) : null}
                      </p>
                    </article>
                  ))}
                </div>
              ))}
            </section>
          ) : null}
        </div>
      ) : null}

      <SourceDrawer
        open={Boolean(drawerEvidence)}
        onOpenChange={(open) => {
          if (!open) setDrawerEvidence(null);
        }}
        evidence={drawerEvidence}
        paperTitle={drawerTitle}
      />
    </div>
  );
}
