import type { ReactNode } from "react";
import { asApiError } from "../api";
import { WarningList } from "../../../../shared/components/WarningList";

export function LoadingState({
  label = "Loading…",
  detail,
  compact = false,
}: {
  label?: string;
  detail?: string;
  compact?: boolean;
}) {
  return (
    <div
      className={`state state--loading${compact ? " state--compact" : ""}`}
      role="status"
      aria-live="polite"
    >
      <span className="spinner" aria-hidden="true" />
      <div>
        <p className="state__title">{label}</p>
        {detail ? <p className="state__detail">{detail}</p> : null}
      </div>
    </div>
  );
}

export function ErrorState({
  error,
  title = "Something went wrong",
  onRetry,
  onOpenSettings,
  compact = false,
}: {
  error: unknown;
  title?: string;
  onRetry?: () => void;
  onOpenSettings?: () => void;
  compact?: boolean;
}) {
  const apiError = asApiError(error);
  const authProblem = apiError.code === "NO_TOKEN" || apiError.code === "UNAUTHORIZED";

  return (
    <div className={`state state--error${compact ? " state--compact" : ""}`} role="alert">
      <div>
        <p className="state__eyebrow">{apiError.code}</p>
        <p className="state__title">{title}</p>
        <p className="state__detail">{apiError.message}</p>
        <div className="state__actions">
          {onRetry ? (
            <button type="button" className="button button--secondary" onClick={onRetry}>
              Try again
            </button>
          ) : null}
          {authProblem && onOpenSettings ? (
            <button type="button" className="button button--primary" onClick={onOpenSettings}>
              Open settings
            </button>
          ) : null}
        </div>
        <WarningList warnings={apiError.warnings} />
      </div>
    </div>
  );
}

export function EmptyState({
  title,
  children,
  action,
}: {
  title: string;
  children?: ReactNode;
  action?: ReactNode;
}) {
  return (
    <div className="state state--empty">
      <p className="state__title">{title}</p>
      {children ? <div className="state__detail">{children}</div> : null}
      {action ? <div className="state__actions">{action}</div> : null}
    </div>
  );
}

export function InlineNotice({
  tone = "info",
  children,
}: {
  tone?: "info" | "warning" | "danger" | "success";
  children: ReactNode;
}) {
  return (
    <div className={`inline-notice inline-notice--${tone}`} role="status">
      {children}
    </div>
  );
}
