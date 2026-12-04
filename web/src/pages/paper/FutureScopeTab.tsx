import { useEffect, useState } from "react";
import {
  ApiError,
  asApiError,
  getFutureScope,
  isAbortError,
  withIngestion,
} from "../../api/client";
import type {
  FutureScopeItem,
  FutureScopeType,
  PaperOut,
  SourceRef,
  WarningMessage,
} from "../../api/types";
import { FutureScopeCard } from "../../components/FutureScopeCard";
import { EmptyState, ErrorState, LoadingState } from "../../components/States";
import { WarningList } from "../../components/WarningList";
import { futureScopeLabel, pluralize } from "../../lib/format";

const TYPE_ORDER: FutureScopeType[] = [
  "explicit_future_work",
  "limitation",
  "open_problem",
];

interface ScopeState {
  items: FutureScopeItem[];
  warnings: WarningMessage[];
  loading: boolean;
  error: ApiError | null;
  jobStatus: string | null;
}

const INITIAL_STATE: ScopeState = {
  items: [],
  warnings: [],
  loading: true,
  error: null,
  jobStatus: null,
};

export function FutureScopeTab({ paper, sources }: { paper: PaperOut; sources: SourceRef[] }) {
  const [includeLimitations, setIncludeLimitations] = useState(true);
  const [state, setState] = useState<ScopeState>(INITIAL_STATE);
  const [version, setVersion] = useState(0);

  useEffect(() => {
    const controller = new AbortController();
    setState(INITIAL_STATE);

    withIngestion(
      () => getFutureScope(paper.id, includeLimitations, controller.signal),
      {
        signal: controller.signal,
        onPending: () => setState((current) => ({ ...current, jobStatus: "queued" })),
        onStatus: (job) => setState((current) => ({ ...current, jobStatus: job.status })),
      },
    )
      .then(({ envelope }) => {
        const data = envelope.data;
        if (!data || !Array.isArray(data.items)) {
          throw new ApiError("The API returned an unexpected future-scope response.", {
            code: "BAD_RESPONSE",
          });
        }
        setState({
          items: data.items,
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
          items: [],
          warnings: [],
          loading: false,
          error: asApiError(caught),
          jobStatus: null,
        });
      });

    return () => controller.abort();
  }, [paper.id, includeLimitations, version]);

  const groups = TYPE_ORDER.map((type) => ({
    type,
    items: state.items.filter((item) => item.type === type),
  })).filter((group) => group.items.length > 0);

  return (
    <div>
      <div className="toolbar">
        <label className="checkbox">
          <input
            type="checkbox"
            checked={includeLimitations}
            onChange={(event) => setIncludeLimitations(event.target.checked)}
          />
          <span>Include limitations as well as future work and open problems</span>
        </label>
        {!state.loading && !state.error ? (
          <span className="hint">{pluralize(state.items.length, "item")}</span>
        ) : null}
      </div>

      {state.loading ? (
        <LoadingState
          label={
            state.jobStatus
              ? `Indexing the paper (${state.jobStatus})…`
              : "Finding future work, limitations and open problems…"
          }
        />
      ) : null}

      {state.error ? (
        <ErrorState
          error={state.error}
          title="Future scope could not be extracted"
          onRetry={() => setVersion((current) => current + 1)}
        />
      ) : null}

      {!state.loading && !state.error ? (
        <>
          <WarningList warnings={state.warnings} />
          {groups.length === 0 ? (
            <EmptyState title="No future scope reported">
              The indexed text contains no verified future-work, limitation or open-problem
              statement.
            </EmptyState>
          ) : (
            <div className="future-groups">
              {groups.map((group) => (
                <section className="future-group" key={group.type}>
                  <h3 className="future-group__title">
                    {futureScopeLabel(group.type)}
                    <span className="section-heading__count">{group.items.length}</span>
                  </h3>
                  <div className="future-list">
                    {group.items.map((item, index) => (
                      <FutureScopeCard
                        key={`${group.type}-${index}`}
                        item={item}
                        paper={paper}
                        sources={sources}
                      />
                    ))}
                  </div>
                </section>
              ))}
            </div>
          )}
        </>
      ) : null}
    </div>
  );
}
