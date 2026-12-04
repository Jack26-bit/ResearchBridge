import { useEffect, useRef, useState, type FormEvent } from "react";
import {
  ApiError,
  asApiError,
  askPaper,
  isAbortError,
  withIngestion,
} from "../../api/client";
import type { AnswerData, PaperOut, SourceRef, WarningMessage } from "../../api/types";
import { ProvenanceBadge, StatusBadge } from "../../components/Badge";
import { EvidenceList } from "../../components/Evidence";
import { ErrorState, LoadingState } from "../../components/States";
import { WarningList } from "../../components/WarningList";

const SUGGESTED_QUESTIONS = [
  "What problem does this paper solve?",
  "What data and metrics are used?",
  "What are the main limitations?",
];

export function AskTab({ paper, sources }: { paper: PaperOut; sources: SourceRef[] }) {
  const [question, setQuestion] = useState("");
  const [answer, setAnswer] = useState<AnswerData | null>(null);
  const [askedQuestion, setAskedQuestion] = useState("");
  const [warnings, setWarnings] = useState<WarningMessage[]>([]);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<ApiError | null>(null);
  const [jobStatus, setJobStatus] = useState<string | null>(null);
  const controllerRef = useRef<AbortController | null>(null);
  const requestId = useRef(0);

  useEffect(() => {
    return () => controllerRef.current?.abort();
  }, []);

  async function submit(event?: FormEvent<HTMLFormElement>) {
    event?.preventDefault();
    const trimmed = question.trim();
    if (!trimmed) {
      return;
    }

    controllerRef.current?.abort();
    const controller = new AbortController();
    controllerRef.current = controller;
    const currentRequest = requestId.current + 1;
    requestId.current = currentRequest;

    setLoading(true);
    setError(null);
    setAnswer(null);
    setWarnings([]);
    setJobStatus(null);
    setAskedQuestion(trimmed);

    try {
      const { envelope } = await withIngestion(
        () => askPaper(paper.id, trimmed, undefined, controller.signal),
        {
          signal: controller.signal,
          onPending: () => setJobStatus("queued"),
          onStatus: (job) => setJobStatus(job.status),
        },
      );
      const data = envelope.data;
      if (!data || (data.status !== "found" && data.status !== "not_reported")) {
        throw new ApiError("The API returned an unexpected answer response.", {
          code: "BAD_RESPONSE",
        });
      }
      if (requestId.current === currentRequest) {
        setAnswer(data);
        setWarnings(envelope.warnings);
      }
    } catch (caught) {
      if (!isAbortError(caught) && requestId.current === currentRequest) {
        setError(asApiError(caught));
      }
    } finally {
      if (requestId.current === currentRequest) {
        setLoading(false);
        setJobStatus(null);
      }
    }
  }

  return (
    <div>
      <form className="ask-form" onSubmit={submit}>
        <div className="field">
          <label htmlFor="ask-question">Ask this paper a question</label>
          <textarea
            id="ask-question"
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
          <span className="hint">
            Answers are AI suggested and must be checked against the cited passages.
          </span>
        </div>
      </form>

      <div className="suggestion-row suggestion-row--compact" aria-label="Suggested questions">
        {SUGGESTED_QUESTIONS.map((suggestion) => (
          <button
            type="button"
            className="suggestion"
            key={suggestion}
            onClick={() => setQuestion(suggestion)}
          >
            {suggestion}
          </button>
        ))}
      </div>

      {loading ? (
        <LoadingState
          label={jobStatus ? `Indexing the paper (${jobStatus})…` : "Reading the passages and checking evidence…"}
        />
      ) : null}

      {error ? (
        <ErrorState
          error={error}
          title="The question could not be answered"
          onRetry={() => void submit()}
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
    </div>
  );
}
