import { useRef, useState, type FormEvent } from "react";
import type {
  AnswerData,
  EquationExplanationData,
  PaperOut,
  SourceRef,
  WarningMessage,
} from "../../../../shared/api/types";
import {
  Badge,
  ProvenanceBadge,
  StatusBadge,
} from "../../../../shared/components/Badge";
import { EvidenceList } from "../../../../shared/components/Evidence";
import { WarningList } from "../../../../shared/components/WarningList";
import {
  ApiError,
  asApiError,
  askPaper,
  explainEquation,
  getSelection,
  withIngestion,
} from "../api";
import { ErrorState, InlineNotice, LoadingState } from "../components/States";

const SUGGESTED_QUESTIONS = [
  "What problem does this paper solve?",
  "What data and metrics are used?",
  "What are the main limitations?",
];

function looksLikeEquation(value: string): boolean {
  return /[=≈≤≥∑∫√^_]|\\frac|\\sum|\\alpha|\\beta|\\theta/.test(value);
}

export function AskTab({
  paper,
  sources,
}: {
  paper: PaperOut;
  sources: SourceRef[];
}) {
  const [question, setQuestion] = useState("");
  const [askedQuestion, setAskedQuestion] = useState("");
  const [answer, setAnswer] = useState<AnswerData | null>(null);
  const [equation, setEquation] = useState<EquationExplanationData | null>(null);
  const [warnings, setWarnings] = useState<WarningMessage[]>([]);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<ApiError | null>(null);
  const [jobStatus, setJobStatus] = useState<string | null>(null);
  const [selectionError, setSelectionError] = useState<string | null>(null);
  const requestId = useRef(0);

  async function ask(text: string) {
    const trimmed = text.trim();
    if (!trimmed) {
      return;
    }
    const currentRequest = requestId.current + 1;
    requestId.current = currentRequest;
    setLoading(true);
    setError(null);
    setSelectionError(null);
    setAnswer(null);
    setEquation(null);
    setWarnings([]);
    setJobStatus(null);
    setAskedQuestion(trimmed);
    setQuestion(trimmed);

    try {
      const { envelope } = await withIngestion(() => askPaper(paper.id, trimmed), {
        onPending: () => {
          if (requestId.current === currentRequest) {
            setJobStatus("queued");
          }
        },
        onStatus: (job) => {
          if (requestId.current === currentRequest) {
            setJobStatus(job.status);
          }
        },
      });
      if (requestId.current !== currentRequest) {
        return;
      }
      const data = envelope.data;
      if (!data || (data.status !== "found" && data.status !== "not_reported")) {
        throw new ApiError("The API returned an unexpected answer response.", {
          code: "BAD_RESPONSE",
        });
      }
      setAnswer(data);
      setWarnings(envelope.warnings);
    } catch (caught) {
      if (requestId.current === currentRequest) {
        setError(asApiError(caught));
      }
    } finally {
      if (requestId.current === currentRequest) {
        setLoading(false);
        setJobStatus(null);
      }
    }
  }

  async function explain(text: string) {
    const trimmed = text.trim();
    if (!trimmed) {
      return;
    }
    const currentRequest = requestId.current + 1;
    requestId.current = currentRequest;
    setLoading(true);
    setError(null);
    setSelectionError(null);
    setAnswer(null);
    setEquation(null);
    setWarnings([]);
    setJobStatus(null);
    setAskedQuestion(trimmed);

    try {
      const { envelope } = await withIngestion(() => explainEquation(paper.id, trimmed), {
        onPending: () => {
          if (requestId.current === currentRequest) {
            setJobStatus("queued");
          }
        },
        onStatus: (job) => {
          if (requestId.current === currentRequest) {
            setJobStatus(job.status);
          }
        },
      });
      if (requestId.current !== currentRequest) {
        return;
      }
      const data = envelope.data;
      if (!data || !Array.isArray(data.symbols)) {
        throw new ApiError("The API returned an unexpected equation response.", {
          code: "BAD_RESPONSE",
        });
      }
      setEquation(data);
      setWarnings(envelope.warnings);
    } catch (caught) {
      if (requestId.current === currentRequest) {
        setError(asApiError(caught));
      }
    } finally {
      if (requestId.current === currentRequest) {
        setLoading(false);
        setJobStatus(null);
      }
    }
  }

  async function explainSelection() {
    setSelectionError(null);
    try {
      const result = await getSelection();
      if (!result.ok || !result.selection?.trim()) {
        setSelectionError(
          result.error ??
            "Select text on the paper page first, then click Explain highlighted text.",
        );
        return;
      }
      const selection = result.selection.trim();
      if (looksLikeEquation(selection)) {
        await explain(selection);
      } else {
        await ask(
          `Explain this passage using only the paper's indexed text:\n\n"${selection}"`,
        );
      }
    } catch (caught) {
      setSelectionError(asApiError(caught).message);
    }
  }

  function submit(event?: FormEvent<HTMLFormElement>) {
    event?.preventDefault();
    void ask(question);
  }

  return (
    <div>
      <form className="ask-form" onSubmit={submit}>
        <div className="field">
          <label htmlFor="ext-ask-question">Ask this paper a question</label>
          <textarea
            id="ext-ask-question"
            rows={3}
            value={question}
            onChange={(event) => setQuestion(event.target.value)}
            placeholder="e.g. Which baseline does the method outperform, and by how much?"
            maxLength={2000}
          />
        </div>
        <div className="ask-form__actions">
          <button
            className="button button--primary"
            type="submit"
            disabled={loading || question.trim().length === 0}
          >
            {loading ? "Asking…" : "Ask with evidence"}
          </button>
          <button
            className="button button--secondary"
            type="button"
            onClick={() => void explainSelection()}
            disabled={loading}
          >
            Explain highlighted text
          </button>
        </div>
        <p className="hint">
          Answers are AI suggested and must be checked against the cited passages. Select an
          equation or a passage on the page, then use Explain highlighted text.
        </p>
      </form>

      <div className="suggestion-row suggestion-row--compact" aria-label="Suggested questions">
        {SUGGESTED_QUESTIONS.map((suggestion) => (
          <button
            type="button"
            className="suggestion"
            key={suggestion}
            onClick={() => void ask(suggestion)}
            disabled={loading}
          >
            {suggestion}
          </button>
        ))}
      </div>

      {selectionError ? <InlineNotice tone="danger">{selectionError}</InlineNotice> : null}

      {loading ? (
        <LoadingState
          label={
            jobStatus
              ? `Indexing the paper (${jobStatus})…`
              : "Reading the passages and checking evidence…"
          }
        />
      ) : null}

      {error ? (
        <ErrorState
          error={error}
          title="The question could not be answered"
          onRetry={() => void ask(askedQuestion)}
        />
      ) : null}

      {!loading && answer ? (
        <article className="answer-card">
          <header className="answer-card__header">
            <div>
              <p className="eyebrow">Question</p>
              <h3>{askedQuestion}</h3>
            </div>
            <div className="badge-row">
              <StatusBadge status={answer.status} />
              <ProvenanceBadge provenance={answer.provenance} />
            </div>
          </header>

          {answer.status === "found" && answer.value ? (
            <>
              <p className="answer-card__text">{answer.value}</p>
              <EvidenceList evidence={answer.evidence} paper={paper} sources={sources} />
            </>
          ) : (
            <p className="not-reported">
              The indexed text does not answer this question. No answer was invented.
            </p>
          )}

          <WarningList warnings={warnings} />
        </article>
      ) : null}

      {!loading && equation ? (
        <article className="answer-card">
          <header className="answer-card__header">
            <div>
              <p className="eyebrow">Equation</p>
              <h3 className="equation-text">{askedQuestion}</h3>
            </div>
            <div className="badge-row">
              <StatusBadge status={equation.status} />
              <ProvenanceBadge provenance={equation.provenance} />
            </div>
          </header>

          {equation.status === "found" && equation.explanation ? (
            <p className="answer-card__text">{equation.explanation}</p>
          ) : (
            <p className="not-reported">
              The indexed text does not explain this equation. No explanation was invented.
            </p>
          )}

          {equation.symbols.length > 0 ? (
            <div className="symbol-list">
              {equation.symbols.map((symbol) => (
                <article className="symbol-card" key={symbol.symbol}>
                  <header className="symbol-card__header">
                    <code>{symbol.symbol}</code>
                    <Badge tone={symbol.defined_in_paper ? "success" : "warning"}>
                      {symbol.defined_in_paper ? "Defined in paper" : "Not defined in paper"}
                    </Badge>
                  </header>
                  <p>{symbol.meaning}</p>
                  {symbol.evidence.length > 0 ? (
                    <EvidenceList
                      evidence={symbol.evidence}
                      paper={paper}
                      sources={sources}
                      label="Symbol evidence"
                      compact
                    />
                  ) : null}
                </article>
              ))}
            </div>
          ) : null}

          <EvidenceList evidence={equation.evidence} paper={paper} sources={sources} />
          <WarningList warnings={warnings} />
        </article>
      ) : null}
    </div>
  );
}
