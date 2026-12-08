import { useState, type FormEvent } from "react";
import { asApiError, getLibrary, getResearchGaps } from "../api/client";
import type { Evidence, ResearchGap, WarningMessage } from "../api/types";
import { Button } from "../components/ui/Button";
import { EmptyState } from "../components/ui/EmptyState";
import { Input } from "../components/ui/Input";
import { ProvenanceMark } from "../components/ui/ProvenanceMark";
import { ReferenceNumeral } from "../components/ui/Sidenote";
import { SourceDrawer } from "../components/ui/SourceDrawer";
import { WarningNote } from "../components/ui/WarningNote";
import { useAsync } from "../hooks/useAsync";
import { humanize } from "../lib/format";

export function ResearchGapsPage() {
  const library = useAsync(async (signal) => {
    const { envelope } = await getLibrary(signal);
    return envelope.data?.items ?? [];
  }, []);

  const [topic, setTopic] = useState("");
  const [selectedIds, setSelectedIds] = useState<string[]>([]);
  const [gaps, setGaps] = useState<ResearchGap[] | null>(null);
  const [warnings, setWarnings] = useState<WarningMessage[]>([]);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [drawerEvidence, setDrawerEvidence] = useState<Evidence | null>(null);
  const [drawerTitle, setDrawerTitle] = useState<string | undefined>(undefined);

  function togglePaper(id: string) {
    setSelectedIds((cur) => (cur.includes(id) ? cur.filter((x) => x !== id) : [...cur, id]));
  }

  async function handleSubmit(event: FormEvent) {
    event.preventDefault();
    if (selectedIds.length === 0 && !topic.trim()) {
      setError("Select at least one paper or enter a research topic.");
      return;
    }
    setLoading(true);
    setError(null);
    setWarnings([]);
    try {
      const { envelope } = await getResearchGaps({
        paperIds: selectedIds.length > 0 ? selectedIds : undefined,
        topic: topic.trim() || undefined,
        maxItems: 10,
      });
      setGaps(envelope.data?.gaps ?? []);
      setWarnings(envelope.warnings);
    } catch (caught) {
      setError(asApiError(caught).message);
    } finally {
      setLoading(false);
    }
  }

  const savedPapers = library.data ?? [];

  return (
    <div className="rb-stack rb-stack--lg" style={{ maxWidth: 920 }}>
      <header style={{ borderBottom: "1px solid var(--rule)", paddingBottom: 16 }}>
        <div className="rb-small-caps muted">Synthesis</div>
        <h1 className="rb-display" style={{ fontSize: "clamp(2rem, 3.5vw, 2.75rem)" }}>
          Research gaps across papers
        </h1>
        <p className="rb-reading muted" style={{ margin: "8px 0 0" }}>
          Aggregate verified future work, limitations, and open problems across selected library
          papers or a topic query.
        </p>
      </header>

      <form
        onSubmit={handleSubmit}
        className="rb-stack"
        style={{
          background: "var(--surface)",
          border: "1px solid var(--rule)",
          borderRadius: "var(--radius-paper)",
          padding: 20,
        }}
      >
        <div>
          <label htmlFor="gaps-topic" className="rb-small-caps" style={{ display: "block", marginBottom: 6 }}>
            Topic (optional when selecting papers below)
          </label>
          <Input
            id="gaps-topic"
            value={topic}
            onChange={(e) => setTopic(e.target.value)}
            placeholder="e.g. efficient long-context transformers"
          />
        </div>

        {savedPapers.length > 0 ? (
          <div>
            <div className="rb-small-caps muted" style={{ marginBottom: 6 }}>
              Library papers ({selectedIds.length} selected)
            </div>
            <div className="rb-stack" style={{ gap: 6, maxHeight: 180, overflowY: "auto" }}>
              {savedPapers.map((item) => (
                <label key={item.paper.id} className="rb-row" style={{ gap: 8, cursor: "pointer", fontSize: 14 }}>
                  <input
                    type="checkbox"
                    checked={selectedIds.includes(item.paper.id)}
                    onChange={() => togglePaper(item.paper.id)}
                  />
                  <span>{item.paper.title}</span>
                </label>
              ))}
            </div>
          </div>
        ) : null}

        <div>
          <Button variant="primary" type="submit" disabled={loading}>
            {loading ? "Extracting gaps…" : "Find research gaps"}
          </Button>
        </div>
      </form>

      {error ? (
        <WarningNote code="GAPS_ERROR" tone="danger">
          {error}
        </WarningNote>
      ) : null}

      {warnings.map((w, idx) => (
        <WarningNote key={`${w.code}-${idx}`} code={w.code}>
          {w.message}
        </WarningNote>
      ))}

      {gaps !== null && gaps.length === 0 ? (
        <EmptyState
          title="No verified research gaps found"
          description="Try selecting full-text papers that include limitations or future-work sections."
        />
      ) : null}

      {gaps && gaps.length > 0 ? (
        <div className="rb-stack">
          {gaps.map((gap, idx) => (
            <article
              key={`${gap.paper_id}-${idx}`}
              style={{
                background: "var(--surface)",
                border: "1px solid var(--rule)",
                borderRadius: "var(--radius-paper)",
                padding: 18,
              }}
            >
              <div className="rb-row" style={{ justifyContent: "space-between", marginBottom: 8 }}>
                <span className="rb-small-caps muted">
                  {humanize(gap.type)} · Confidence: {gap.confidence} · {gap.paper_title}
                </span>
                <ProvenanceMark provenance={gap.provenance} />
              </div>
              <p className="rb-reading" style={{ margin: 0, fontSize: 17 }}>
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
