import { ApiError, getImplementations } from "../../api/client";
import type { PaperOut } from "../../api/types";
import { Badge, ProvenanceBadge, SourceBadge } from "../../components/Badge";
import { EmptyState, ErrorState, LoadingState } from "../../components/States";
import { WarningList } from "../../components/WarningList";
import { useAsync } from "../../hooks/useAsync";
import { formatStars } from "../../lib/format";

export function CodeTab({ paper }: { paper: PaperOut }) {
  const state = useAsync(
    async (signal) => {
      const { envelope } = await getImplementations(paper.id, 5, signal);
      if (!envelope.data) {
        throw new ApiError("The implementation lookup returned no data.", {
          code: "BAD_RESPONSE",
        });
      }
      return { data: envelope.data, warnings: envelope.warnings };
    },
    [paper.id],
  );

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
          onRetry={state.reload}
        />
      ) : null}

      {!state.loading && !state.error ? (
        <>
          <WarningList warnings={state.data?.warnings ?? []} />
          {state.data && state.data.data.repositories.length > 0 ? (
            <div className="repo-list">
              {state.data.data.repositories.map((repo) => (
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
