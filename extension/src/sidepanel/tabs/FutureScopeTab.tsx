import { useEffect, useState } from "react";
import type {
  FutureScopeItem,
  FutureScopeType,
  PaperOut,
  SourceRef,
  WarningMessage,
} from "../../../../shared/api/types";
import { FutureScopeCard } from "../../../../shared/components/FutureScopeCard";
import { WarningList } from "../../../../shared/components/WarningList";
import { futureScopeLabel, pluralize } from "../../../../shared/lib/format";
import { buildFutureScopePrompt } from "../../shared/handoff";
import { ApiError, asApiError, getFutureScope, withIngestion } from "../api";
import { EmptyState, ErrorState, InlineNotice, LoadingState } from "../components/States";
import { copyText } from "../lib/clipboard";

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

export function FutureScopeTab({
  paper,
  sources,
}: {
  paper: PaperOut;
  sources: SourceRef[];
}) {
  const [includeLimitations, setIncludeLimitations] = useState(true);
  const [state, setState] = useState<ScopeState>(INITIAL_STATE);
  const [version, setVersion] = useState(0);
  const [copyStatus, setCopyStatus] = useState<string | null>(null);
  const [copyError, setCopyError] = useState<string | null>(null);
  const [preview, setPreview] = useState(false);

  useEffect(() => {
    let cancelled = false;
    setState(INITIAL_STATE);

    withIngestion(() => getFutureScope(paper.id, includeLimitations), {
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
        if (cancelled) {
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

    return () => {
      cancelled = true;
    };
  }, [paper.id, includeLimitations, version]);

  const groups = TYPE_ORDER.map((type) => ({
    type,
    items: state.items.filter((item) => item.type === type),
  })).filter((group) => group.items.length > 0);

  const prompt = buildFutureScopePrompt(paper, state.items);

  async function sendToAgent() {
    setCopyStatus(null);
    setCopyError(null);
    const copied = await copyText(prompt);
    if (copied) {
      setCopyStatus(
        "Copied an agent-ready prompt. Paste it into Claude Code, OpenCode or another MCP client.",
      );
    } else {
      setCopyError("The clipboard was unavailable. Select the preview text and copy it manually.");
      setPreview(true);
    }
  }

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

          <div className="handoff-card">
            <h3>Send future scope to my agent</h3>
            <p className="hint">
              The extension cannot push to an agent directly. It copies a Markdown prompt that
              tells Claude Code or OpenCode to call <code>extract_future_scope</code>,{" "}
              <code>find_research_gaps</code> and <code>suggest_improvements</code> with this paper
              id and the verified evidence.
            </p>
            <div className="toolbar">
              <button
                type="button"
                className="button button--primary button--small"
                onClick={() => void sendToAgent()}
              >
                Copy agent-ready prompt
              </button>
              <button
                type="button"
                className="button button--ghost button--small"
                onClick={() => setPreview((current) => !current)}
                aria-expanded={preview}
              >
                {preview ? "Hide preview" : "Preview prompt"}
              </button>
            </div>
            {copyStatus ? <InlineNotice tone="success">{copyStatus}</InlineNotice> : null}
            {copyError ? <InlineNotice tone="danger">{copyError}</InlineNotice> : null}
            {preview ? <pre className="handoff-preview">{prompt}</pre> : null}
          </div>
        </>
      ) : null}
    </div>
  );
}
