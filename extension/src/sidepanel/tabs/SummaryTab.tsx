import { useEffect, useState } from "react";
import type {
  ExtractedField,
  PaperOut,
  SourceRef,
  SummaryMode,
  WarningMessage,
} from "../../../../shared/api/types";
import { FieldCard } from "../../../../shared/components/FieldCard";
import { WarningList } from "../../../../shared/components/WarningList";
import { ApiError, asApiError, getSummary, withIngestion } from "../api";
import { EmptyState, ErrorState, LoadingState } from "../components/States";

const MODES: Array<{ id: SummaryMode; label: string; description: string }> = [
  { id: "skim", label: "Skim", description: "Problem, method and headline results" },
  { id: "understand", label: "Understand", description: "Concepts, choices and context" },
  { id: "reproduce", label: "Reproduce", description: "Data, settings and implementation detail" },
];

interface SummaryState {
  fields: ExtractedField[];
  warnings: WarningMessage[];
  loading: boolean;
  error: ApiError | null;
  jobStatus: string | null;
}

const INITIAL_STATE: SummaryState = {
  fields: [],
  warnings: [],
  loading: true,
  error: null,
  jobStatus: null,
};

export function SummaryTab({
  paper,
  sources,
}: {
  paper: PaperOut;
  sources: SourceRef[];
}) {
  const [mode, setMode] = useState<SummaryMode>("skim");
  const [state, setState] = useState<SummaryState>(INITIAL_STATE);
  const [version, setVersion] = useState(0);

  useEffect(() => {
    let cancelled = false;
    setState(INITIAL_STATE);

    withIngestion(() => getSummary(paper.id, mode), {
      onPending: () => {
        if (!cancelled) {
          setState((current) => ({ ...current, jobStatus: "queued" }));
        }
      },
      onStatus: (job) => {
        if (!cancelled) {
          setState((current) => ({ ...current, jobStatus: job.status }));
        }
      },
    })
      .then(({ envelope }) => {
        if (cancelled) {
          return;
        }
        const data = envelope.data;
        if (!data || !Array.isArray(data.fields)) {
          throw new ApiError("The API returned an unexpected summary response.", {
            code: "BAD_RESPONSE",
          });
        }
        setState({
          fields: data.fields,
          warnings: envelope.warnings,
          loading: false,
          error: null,
          jobStatus: null,
        });
      })
      .catch((caught: unknown) => {
        if (cancelled) {
          return;
        }
        setState({
          fields: [],
          warnings: [],
          loading: false,
          error: asApiError(caught),
          jobStatus: null,
        });
      });

    return () => {
      cancelled = true;
    };
  }, [paper.id, mode, version]);

  return (
    <div>
      <div className="mode-selector" role="group" aria-label="Summary mode">
        {MODES.map((option) => (
          <button
            key={option.id}
            type="button"
            className={`mode${mode === option.id ? " mode--active" : ""}`}
            aria-pressed={mode === option.id}
            onClick={() => setMode(option.id)}
          >
            <span className="mode__label">{option.label}</span>
            <span className="mode__description">{option.description}</span>
          </button>
        ))}
      </div>
      <p className="hint">
        Every field is extracted only from indexed passages. Fields the paper does not report are
        labelled <strong>Not reported</strong>.
      </p>

      {state.loading ? (
        <LoadingState
          label={
            state.jobStatus
              ? `Indexing the paper (${state.jobStatus})…`
              : "Building a cited summary…"
          }
          detail={
            state.jobStatus
              ? "The first read downloads and indexes the open-access PDF."
              : undefined
          }
        />
      ) : null}

      {state.error ? (
        <ErrorState
          error={state.error}
          title="The summary could not be built"
          onRetry={() => setVersion((current) => current + 1)}
        />
      ) : null}

      {!state.loading && !state.error ? (
        <>
          <WarningList warnings={state.warnings} />
          {state.fields.length === 0 ? (
            <EmptyState title="No fields were extracted">
              The paper has no indexed text for this view.
            </EmptyState>
          ) : (
            <div className="field-grid">
              {state.fields.map((field, index) => (
                <FieldCard
                  key={`${field.name ?? "field"}-${index}`}
                  field={field}
                  index={index}
                  paper={paper}
                  sources={sources}
                />
              ))}
            </div>
          )}
        </>
      ) : null}
    </div>
  );
}
