import type { ReactNode } from "react";

export function EmptyState({
  title,
  description,
  action,
}: {
  title: string;
  description: string;
  action?: ReactNode;
}) {
  return (
    <div className="rb-empty-state">
      <h3 style={{ fontFamily: "var(--font-reading)", margin: "0 0 6px", fontSize: 20 }}>
        {title}
      </h3>
      <p className="muted" style={{ margin: "0 auto 14px", maxWidth: "48ch" }}>
        {description}
      </p>
      {action}
    </div>
  );
}
