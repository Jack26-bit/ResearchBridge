import { useEffect, useState } from "react";
import {
  ApiError,
  asApiError,
  getMethodology,
  getResults,
  getSummary,
  isAbortError,
  withIngestion,
} from "../../api/client";
import type {
  ExtractedField,
  PaperOut,
  SourceRef,
  SummaryMode,
  WarningMessage,
} from "../../api/types";
import { FieldCard } from "../../components/FieldCard";
import { EmptyState, ErrorState, LoadingState } from "../../components/States";
import { WarningList } from "../../components/WarningList";

export type ExtractionKind = "summary" | "methodology" | "results";

interface ExtractionState {
  fields: ExtractedField[];
  warnings: WarningMessage[];
  loading: boolean;
  error: ApiError | null;
  jobStatus: string | null;
}

const INITIAL_STATE: ExtractionState = {
  fields: [],
  warnings: [],
  loading: true,
  error: null,
  jobStatus: null,
};

const LOADING_LABELS: Record<ExtractionKind, string> = {
  summary: "Building a cited summary…",
  methodology: "Extracting the methodology…",
  results: "Extracting datasets, metrics and results…",
};

export function ExtractionPanel({
  paper,
  sources,
  kind,
  mode,
}: {
  paper: PaperOut;
  sources: SourceRef[];
  kind: ExtractionKind;
  mode?: SummaryMode;
}) {
  const [state, setState] = useState<ExtractionState>(INITIAL_STATE);
  const [version, setVersion] = useState(0);

  useEffect(() => {
    const controller = new AbortController();
    setState(INITIAL_STATE);

    const call =
      kind === "summary"
        ? () => getSummary(paper.id, mode ?? "skim", controller.signal)
        : kind === "methodology"
          ? () => getMethodology(paper.id, controller.signal)
          : () => getResults(paper.id, controller.signal);

    withIngestion(call, {
      signal: controller.signal,
      onPending: () => {
        setState((current) => ({ ...current, jobStatus: "queued" }));
      },
      onStatus: (job) => {
        setState((current) => ({ ...current, jobStatus: job.status }));
      },
    })
      .then(({ envelope }) => {
        const data = envelope.data as { fields?: unknown } | null;
        if (!data || !Array.isArray(data.fields)) {
          throw new ApiError("The API returned an unexpected extraction response.", {
            code: "BAD_RESPONSE",
          });
        }
        setState({
          fields: data.fields as ExtractedField[],
          warnings: envelope.warnings,
          loading: false,
          error: null,
          jobStatus: null,
        });
      })
      .catch((caught: unknown) => {
        if (isAbortError(caught)) {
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

    return () => controller.abort();
  }, [paper.id, kind, mode, version]);

  if (state.loading) {
    const label = state.jobStatus
      ? `Indexing the paper (${state.jobStatus})…`
      : LOADING_LABELS[kind];
    return (
      <LoadingState
        label={label}
        detail={state.jobStatus ? "The first read downloads and indexes the open-access PDF." : undefined}
      />
    );
  }

  if (state.error) {
    return (
      <ErrorState
        error={state.error}
        title="This extraction could not be completed"
        onRetry={() => setVersion((current) => current + 1)}
      />
    );
  }

  if (state.fields.length === 0) {
    return <EmptyState title="No fields were extracted">The paper has no indexed text for this view.</EmptyState>;
  }

  const missing = state.fields.filter((field) => field.status === "not_reported").length;

  return (
    <div className="extraction">
      <WarningList warnings={state.warnings} />
      {missing > 0 ? (
        <p className="hint">
          {missing} of {state.fields.length} fields are not reported in the indexed text. They are
          shown rather than hidden.
        </p>
      ) : null}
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
    </div>
  );
}
