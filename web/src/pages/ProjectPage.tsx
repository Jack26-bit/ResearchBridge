import { useState, type FormEvent } from "react";
import { Link } from "react-router-dom";
import { analyseProject, asApiError, getLibrary, suggestImprovements } from "../api/client";
import type {
  Evidence,
  ProjectAnalysis,
  SuggestionsData,
  WarningMessage,
} from "../api/types";
import { Button } from "../components/ui/Button";
import { EmptyState } from "../components/ui/EmptyState";
import { Textarea } from "../components/ui/Input";
import { ProvenanceLegend, ProvenanceMark } from "../components/ui/ProvenanceMark";
import { ReferenceNumeral } from "../components/ui/Sidenote";
import { SourceDrawer } from "../components/ui/SourceDrawer";
import { WarningNote } from "../components/ui/WarningNote";
import { useAsync } from "../hooks/useAsync";

export function ProjectPage() {
  const library = useAsync(async (signal) => {
    const { envelope } = await getLibrary(signal);
    return envelope.data?.items ?? [];
  }, []);

  const [summary, setSummary] = useState(
    "Satellite image classification pipeline using ResNet-18 with PyTorch.",
  );
  const [filesText, setFilesText] = useState(
    "demo/sample_project/README.md\ndemo/sample_project/requirements.txt\ndemo/sample_project/config.json",
  );
  const [selectedPaperIds, setSelectedPaperIds] = useState<string[]>([]);
  const [analysis, setAnalysis] = useState<ProjectAnalysis | null>(null);
  const [suggestions, setSuggestions] = useState<SuggestionsData | null>(null);
  const [warnings, setWarnings] = useState<WarningMessage[]>([]);
  const [loadingAnalyse, setLoadingAnalyse] = useState(false);
  const [loadingSuggest, setLoadingSuggest] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [drawerEvidence, setDrawerEvidence] = useState<Evidence | null>(null);

  function togglePaper(id: string) {
    setSelectedPaperIds((cur) =>
      cur.includes(id) ? cur.filter((x) => x !== id) : cur.length < 10 ? [...cur, id] : cur,
    );
  }

  async function handleAnalyse(event: FormEvent) {
    event.preventDefault();
    setLoadingAnalyse(true);
    setError(null);
    setWarnings([]);
    try {
      const files = filesText
        .split(/[\n,]/)
        .map((s) => s.trim())
        .filter(Boolean);
      const { envelope } = await analyseProject({ summary, files });
      setAnalysis(envelope.data);
      setWarnings(envelope.warnings);
    } catch (caught) {
      setError(asApiError(caught).message);
    } finally {
      setLoadingAnalyse(false);
    }
  }

  async function handleSuggest() {
    if (!analysis) {
      setError("Run project analysis first.");
      return;
    }
    if (selectedPaperIds.length === 0) {
      setError("Select at least 1 paper from your library.");
      return;
    }
    setLoadingSuggest(true);
    setError(null);
    try {
      const { envelope } = await suggestImprovements({
        projectContext: analysis,
        paperIds: selectedPaperIds,
        maxItems: 5,
      });
      setSuggestions(envelope.data);
      setWarnings((cur) => [...cur, ...envelope.warnings]);
    } catch (caught) {
      setError(asApiError(caught).message);
    } finally {
      setLoadingSuggest(false);
    }
  }

  const savedPapers = library.data ?? [];

  return (
    <div className="rb-stack rb-stack--lg">
      <header style={{ borderBottom: "1px solid var(--rule)", paddingBottom: 16 }}>
        <div className="rb-small-caps muted">Project Intelligence Studio</div>
        <h1 className="rb-display" style={{ fontSize: "clamp(2rem, 3.5vw, 2.75rem)" }}>
          Project analysis & grounded suggestions
        </h1>
        <p className="rb-reading muted" style={{ margin: "8px 0 0" }}>
          Inspect an explicit file allowlist under <code>PROJECT_ROOT</code> and connect published
          future-scope statements to concrete project improvements.
        </p>
      </header>

      {error ? (
        <WarningNote code="PROJECT_ERROR" tone="danger">
          {error}
        </WarningNote>
      ) : null}

      {warnings.map((w, idx) => (
        <WarningNote key={`${w.code}-${idx}`} code={w.code}>
          {w.message}
        </WarningNote>
      ))}

      <div className="rb-studio-grid">
        {/* Left: Project Summary + Explicit File Allowlist + Read Policy */}
        <section
          aria-label="Project allowlist and analysis"
          style={{
            background: "var(--surface)",
            border: "1px solid var(--rule)",
            borderRadius: "var(--radius-paper)",
            padding: 20,
          }}
        >
          <form onSubmit={handleAnalyse} className="rb-stack">
            <div>
              <label htmlFor="proj-summary" className="rb-small-caps" style={{ display: "block", marginBottom: 6 }}>
                Project summary
              </label>
              <Textarea
                id="proj-summary"
                rows={3}
                value={summary}
                onChange={(e) => setSummary(e.target.value)}
                required
              />
            </div>

            <div>
              <label htmlFor="proj-files" className="rb-small-caps" style={{ display: "block", marginBottom: 6 }}>
                Explicit file allowlist (one path per line)
              </label>
              <Textarea
                id="proj-files"
                rows={4}
                className="rb-mono"
                style={{ fontSize: 12.5 }}
                value={filesText}
                onChange={(e) => setFilesText(e.target.value)}
              />
            </div>

            <Button variant="primary" type="submit" disabled={loadingAnalyse}>
              {loadingAnalyse ? "Analysing…" : "Analyse allowlisted files"}
            </Button>
          </form>

          {analysis ? (
            <div className="rb-stack" style={{ marginTop: 20, borderTop: "1px solid var(--rule)", paddingTop: 16 }}>
              <ProvenanceMark provenance={analysis.provenance} />
              <div style={{ fontSize: 13.5 }}>
                <strong>Task type:</strong> {analysis.task_type}
              </div>
              <div style={{ fontSize: 13.5 }}>
                <strong>Stack:</strong> {analysis.stack.join(", ") || "None detected"}
              </div>
              <div style={{ fontSize: 13.5 }}>
                <strong>Read policy:</strong>{" "}
                <span className="muted">{analysis.read_policy}</span>
              </div>

              <div>
                <div className="rb-small-caps muted" style={{ marginBottom: 6 }}>
                  File audit ({analysis.files_read.length} read · {analysis.files_skipped.length} skipped)
                </div>
                <ul style={{ listStyle: "none", margin: 0, padding: 0, fontSize: 12.5 }}>
                  {analysis.files_read.map((f) => (
                    <li key={f.path} style={{ padding: "4px 0", borderBottom: "1px solid var(--rule)" }}>
                      <span className="rb-mono">{f.path}</span>{" "}
                      <span style={{ color: "var(--verdigris)" }}>
                        read ({f.bytes} B)
                      </span>
                    </li>
                  ))}
                  {analysis.files_skipped.map((f) => (
                    <li key={f.path} style={{ padding: "4px 0", borderBottom: "1px solid var(--rule)" }}>
                      <span className="rb-mono">{f.path}</span>{" "}
                      <span style={{ color: "var(--oxblood)" }}>
                        skipped — {f.reason}
                      </span>
                    </li>
                  ))}
                </ul>
              </div>
            </div>
          ) : null}
        </section>

        {/* Right: Paper Selection + Ranked Suggestions */}
        <section aria-label="Improvement suggestions" className="rb-stack">
          <div
            style={{
              background: "var(--surface)",
              border: "1px solid var(--rule)",
              borderRadius: "var(--radius-paper)",
              padding: 20,
            }}
          >
            <div className="rb-small-caps muted" style={{ marginBottom: 8 }}>
              Select 1–10 library papers for suggestions
            </div>
            {library.error ? (
              <WarningNote code={library.error.code} tone="danger">
                {library.error.message}
              </WarningNote>
            ) : savedPapers.length === 0 ? (
              <p className="muted" style={{ fontSize: 14, margin: 0 }}>
                Save papers in <Link to="/library">Library</Link> first.
              </p>
            ) : (
              <div className="rb-stack" style={{ gap: 8, maxHeight: 200, overflowY: "auto" }}>
                {savedPapers.map((item) => (
                  <label key={item.paper.id} className="rb-row" style={{ gap: 8, cursor: "pointer", fontSize: 14 }}>
                    <input
                      type="checkbox"
                      checked={selectedPaperIds.includes(item.paper.id)}
                      onChange={() => togglePaper(item.paper.id)}
                    />
                    <span>{item.paper.title}</span>
                  </label>
                ))}
              </div>
            )}

            <div style={{ marginTop: 14 }}>
              <Button
                variant="primary"
                disabled={loadingSuggest || !analysis || selectedPaperIds.length === 0}
                onClick={() => void handleSuggest()}
              >
                {loadingSuggest ? "Matching future scope…" : "Generate grounded suggestions"}
              </Button>
            </div>
          </div>

          {suggestions ? (
            <div className="rb-stack">
              <ProvenanceLegend />
              {suggestions.suggestions.length === 0 ? (
                <EmptyState
                  title="No grounded suggestions"
                  description="None of the selected papers yielded verified future-scope statements applicable to this project."
                />
              ) : (
                suggestions.suggestions.map((item, idx) => (
                  <article
                    key={idx}
                    style={{
                      background: "var(--surface)",
                      border: "1px solid var(--rule)",
                      borderRadius: "var(--radius-paper)",
                      padding: 18,
                    }}
                  >
                    <div className="rb-row" style={{ justifyContent: "space-between", marginBottom: 10 }}>
                      <span className="rb-small-caps muted">
                        Effort: {item.effort} · Project fact: {item.project_fact}
                      </span>
                      <ProvenanceMark provenance={item.provenance} />
                    </div>

                    <div
                      style={{
                        padding: 12,
                        background: "var(--bg)",
                        borderLeft: "2px solid var(--verdigris)",
                        marginBottom: 12,
                      }}
                    >
                      <div style={{ marginBottom: 4 }}>
                        <ProvenanceMark provenance="published" />
                      </div>
                      <p className="rb-reading" style={{ margin: 0, fontSize: 15 }}>
                        “{item.authors_statement}”
                        {item.future_scope.evidence[0] ? (
                          <ReferenceNumeral
                            index={idx + 1}
                            onSelect={() => setDrawerEvidence(item.future_scope.evidence[0])}
                          />
                        ) : null}
                      </p>
                    </div>

                    <div
                      style={{
                        padding: 12,
                        borderLeft: "2px solid var(--oxblood)",
                        background: "var(--surface-raised)",
                      }}
                    >
                      <div style={{ marginBottom: 4 }}>
                        <ProvenanceMark provenance="ai_suggested" />
                      </div>
                      <p className="rb-ai-text" style={{ margin: "0 0 6px", fontSize: 15 }}>
                        {item.suggestion}
                      </p>
                      <div className="muted" style={{ fontSize: 13 }}>
                        Expected benefit: {item.benefit}
                      </div>
                    </div>
                  </article>
                ))
              )}
            </div>
          ) : null}
        </section>
      </div>

      <SourceDrawer
        open={Boolean(drawerEvidence)}
        onOpenChange={(open) => {
          if (!open) setDrawerEvidence(null);
        }}
        evidence={drawerEvidence}
      />
    </div>
  );
}
