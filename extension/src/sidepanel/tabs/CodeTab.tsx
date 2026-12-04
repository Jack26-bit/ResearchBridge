import { useEffect, useState } from "react";
import type {
  ImplementationRepo,
  PaperOut,
  WarningMessage,
} from "../../../../shared/api/types";
import { Badge, ProvenanceBadge, SourceBadge } from "../../../../shared/components/Badge";
import { WarningList } from "../../../../shared/components/WarningList";
import { formatStars } from "../../../../shared/lib/format";
import { ApiError, asApiError, getImplementations } from "../api";
import { EmptyState, ErrorState, LoadingState } from "../components/States";

interface CodeState {
  repositories: ImplementationRepo[];
  warnings: WarningMessage[];
  loading: boolean;
  error: ApiError | null;
}

const INITIAL_STATE: CodeState = {
  repositories: [],
  warnings: [],
  loading: true,
  error: null,
};

export function CodeTab({ paper }: { paper: PaperOut }) {
  const [state, setState] = useState<CodeState>(INITIAL_STATE);
  const [version, setVersion] = useState(0);

  useEffect(() => {
    let cancelled = false;
    setState(INITIAL_STATE);

    getImplementations(paper.id, 5)
      .then(({ envelope }) => {
        if (cancelled) {
          return;
        }
        const data = envelope.data;
        if (!data || !Array.isArray(data.repositories)) {
          throw new ApiError("The implementation lookup returned no data.", {
            code: "BAD_RESPONSE",
          });
        }
        setState({
          repositories: data.repositories,
          warnings: envelope.warnings,
          loading: false,
          error: null,
        });
      })
      .catch((caught: unknown) => {
        if (cancelled) {
          return;
        }
        setState({
          repositories: [],
          warnings: [],
          loading: false,
          error: asApiError(caught),
        });
      });

    return () => {
      cancelled = true;
    };
  }, [paper.id, version]);

  return (
    <div>
      <p className="hint">
        ResearchBridge only lists repositories linked from the paper, its source pages or Papers
        with Code. It never guesses a repository from the title.
      </p>

      {state.loading ? <LoadingState label="Looking for linked code repositories…" /> : null}

      {state.error ? (
        <ErrorState
          error={state.error}
          title="Linked repositories could not be loaded"
          onRetry={() => setVersion((current) => current + 1)}
        />
      ) : null}

      {!state.loading && !state.error ? (
        <>
          <WarningList warnings={state.warnings} />
          {state.repositories.length > 0 ? (
            <div className="repo-list">
              {state.repositories.map((repo) => (
                <article className="repo-card" key={repo.url}>
                  <div className="repo-card__header">
                    <h3>
                      <a href={repo.url} target="_blank" rel="noreferrer noopener">
                        {repo.name} ↗
                      </a>
                    </h3>
                    <div className="badge-row">
                      <ProvenanceBadge provenance={repo.provenance} />
                      <SourceBadge source={repo.source} />
                    </div>
                  </div>
                  <p className="repo-card__meta">
                    {repo.owner ? <span>{repo.owner}</span> : null}
                    <span>{formatStars(repo.stars)}</span>
                    {repo.framework ? <Badge tone="neutral">{repo.framework}</Badge> : null}
                    {repo.license ? <Badge tone="neutral">{repo.license}</Badge> : null}
                  </p>
                  <p className="hint">Linked from {repo.linked_from}</p>
                </article>
              ))}
            </div>
          ) : (
            <EmptyState title="No linked repository found">
              No repository was linked from this paper, its source pages or Papers with Code. No
              repository was guessed.
            </EmptyState>
          )}
        </>
      ) : null}
    </div>
  );
}
