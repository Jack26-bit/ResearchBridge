import { Warning } from "@phosphor-icons/react";
import type { ReactNode } from "react";

export function WarningNote({
  code,
  tone = "warning",
  children,
}: {
  code?: string;
  tone?: "warning" | "danger";
  children: ReactNode;
}) {
  return (
    <div
      className={`rb-warning-note${tone === "danger" ? " rb-warning-note--danger" : ""}`}
      role="status"
    >
      <Warning size={18} weight="light" aria-hidden="true" style={{ flexShrink: 0, marginTop: 2 }} />
      <div>
        {code ? <div className="rb-warning-note__code">{code}</div> : null}
        <div>{children}</div>
      </div>
    </div>
  );
}
