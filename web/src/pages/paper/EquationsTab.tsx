import { useState, type FormEvent } from "react";
import { asApiError, explainEquation, withIngestion } from "../../api/client";
import type { EquationExplanationData, Evidence, PaperOut, WarningMessage } from "../../api/types";
import { StatusBadge } from "../../components/Badge";
import { Button } from "../../components/ui/Button";
import { EmptyState } from "../../components/ui/EmptyState";
import { Textarea } from "../../components/ui/Input";
import { ProvenanceMark } from "../../components/ui/ProvenanceMark";
import { ReferenceNumeral } from "../../components/ui/Sidenote";
import { WarningNote } from "../../components/ui/WarningNote";

export function EquationsTab({
  paper,
  onSelectEvidence,
}: {
  paper: PaperOut;
  onSelectEvidence?: (evidence: Evidence) => void;
}) {
  const [equation, setEquation] = useState("");
  const [result, setResult] = useState<EquationExplanationData | null>(null);
  const [warnings, setWarnings] = useState<WarningMessage[]>([]);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function handleSubmit(event: FormEvent) {
    event.preventDefault();
    const trimmed = equation.trim();
    if (!trimmed) return;
    setLoading(true);
    setError(null);
    setWarnings([]);
    try {
      const { envelope } = await withIngestion(() => explainEquation(paper.id, trimmed));
      setResult(envelope.data);
      setWarnings(envelope.warnings);
    } catch (caught) {
      setError(asApiError(caught).message);
    } finally {
      setLoading(false);
    }
  }

  return (
    <div className="rb-stack">
      <form onSubmit={handleSubmit} className="rb-stack">
        <div>
          <label htmlFor="eq-input" className="rb-small-caps" style={{ display: "block", marginBottom: 6 }}>
            Equation text or label (e.g. Equation (1) or Attention(Q, K, V) = ...)
          </label>
          <Textarea
            id="eq-input"
            rows={2}
            className="rb-mono"
            value={equation}
            onChange={(e) => setEquation(e.target.value)}
            placeholder="Paste an equation or equation number from this paper…"
            required
          />
        </div>
        <div className="rb-row">
          <Button variant="primary" type="submit" disabled={loading || !equation.trim()}>
            {loading ? "Explaining…" : "Explain equation"}
          </Button>
          <span className="muted" style={{ fontSize: 13 }}>
            Symbol definitions come strictly from surrounding indexed passages.
          </span>
        </div>
      </form>

      {error ? (
        <WarningNote code="EQUATION_ERROR" tone="danger">
          {error}
        </WarningNote>
      ) : null}

      {warnings.map((w, idx) => (
        <WarningNote key={`${w.code}-${idx}`} code={w.code}>
          {w.message}
        </WarningNote>
      ))}

      {result ? (
        <article
          style={{
            background: "var(--surface)",
            border: "1px solid var(--rule)",
            borderRadius: "var(--radius-paper)",
            padding: 20,
          }}
        >
          <div className="rb-row" style={{ justifyContent: "space-between", marginBottom: 12 }}>
            <div className="badge-row">
              <StatusBadge status={result.status} />
              <ProvenanceMark provenance={result.provenance} />
            </div>
            {result.evidence[0] ? (
              <ReferenceNumeral
                index={1}
                onSelect={() => onSelectEvidence?.(result.evidence[0])}
              />
            ) : null}
          </div>

          <pre className="rb-mono" style={{ margin: "0 0 12px", fontSize: 13, overflowX: "auto" }}>
            {result.equation}
          </pre>

          {result.explanation ? (
            <p className="rb-reading rb-ai-text" style={{ margin: "0 0 16px", fontSize: 17 }}>
              {result.explanation}
            </p>
          ) : (
            <EmptyState
              title="Not reported in indexed passages"
              description="The surrounding paper text did not contain enough context to explain this equation."
            />
          )}

          {result.symbols.length > 0 ? (
            <div className="rb-table-wrap">
              <table className="rb-table">
                <thead>
                  <tr>
                    <th>Symbol</th>
                    <th>Meaning</th>
                    <th>Defined in paper</th>
                  </tr>
                </thead>
                <tbody>
                  {result.symbols.map((sym, idx) => (
                    <tr key={`${sym.symbol}-${idx}`}>
                      <td className="rb-mono">{sym.symbol}</td>
                      <td>
                        {sym.meaning}
                        {sym.evidence[0] ? (
                          <ReferenceNumeral
                            index={idx + 2}
                            onSelect={() => onSelectEvidence?.(sym.evidence[0])}
                          />
                        ) : null}
                      </td>
                      <td className="rb-small-caps">
                        {sym.defined_in_paper ? "Yes" : "Not defined in paper"}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          ) : null}
        </article>
      ) : null}
    </div>
  );
}
