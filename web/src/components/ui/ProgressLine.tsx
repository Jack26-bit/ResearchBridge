const DEFAULT_STAGES = ["Queued", "Running", "Indexed"];

export function ProgressLine({
  status,
  stages = DEFAULT_STAGES,
}: {
  status: "queued" | "running" | "done" | "failed" | string;
  stages?: string[];
}) {
  const normalized = status.toLowerCase();
  const activeIdx =
    normalized === "done"
      ? stages.length - 1
      : normalized === "running"
        ? Math.min(1, stages.length - 1)
        : 0;
  const pct =
    normalized === "done"
      ? 100
      : normalized === "failed"
        ? 100
        : Math.round(((activeIdx + 1) / stages.length) * 100);

  return (
    <div className="rb-progress-line" role="progressbar" aria-valuenow={pct} aria-valuemin={0} aria-valuemax={100}>
      <div className="rb-progress-line__stages">
        {stages.map((stage, i) => (
          <span
            key={stage}
            className={i <= activeIdx ? "rb-progress-line__stage--active" : ""}
          >
            {i > 0 ? "→ " : ""}
            {stage}
          </span>
        ))}
      </div>
      <div className="rb-progress-line__track">
        <div
          className="rb-progress-line__fill"
          style={{
            width: `${pct}%`,
            background: normalized === "failed" ? "var(--oxblood)" : "var(--brass)",
          }}
        />
      </div>
    </div>
  );
}
