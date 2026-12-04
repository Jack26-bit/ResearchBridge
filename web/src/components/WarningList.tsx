import type { WarningMessage } from "../api/types";

const DANGER_CODES = new Set([
  "EVIDENCE_UNSUPPORTED",
  "EXTRACTION_FAILED",
  "INGESTION_FAILED",
  "FULL_TEXT_UNAVAILABLE",
  "SOURCE_FALLBACK_FAILED",
  "NO_PASSAGES",
  "NO_PAPERS",
  "INTERNAL_ERROR",
  "INVALID_INPUT",
  "NOT_FOUND",
  "UNAUTHORIZED",
]);

const INFO_CODES = new Set([
  "SOURCE_FALLBACK",
  "TITLE_FROM_FILENAME",
  "SYMBOL_EVIDENCE_DROPPED",
]);

function toneFor(code: string): "danger" | "warning" | "info" {
  if (DANGER_CODES.has(code)) {
    return "danger";
  }
  if (INFO_CODES.has(code)) {
    return "info";
  }
  return "warning";
}

export function WarningList({
  warnings,
  title = "Warnings",
}: {
  warnings: WarningMessage[];
  title?: string;
}) {
  if (!warnings.length) {
    return null;
  }
  return (
    <section className="warnings" aria-label={title}>
      <h3 className="warnings__title">
        {title} <span className="warnings__count">{warnings.length}</span>
      </h3>
      <ul className="warnings__list">
        {warnings.map((warning, index) => (
          <li
            className={`warning warning--${toneFor(warning.code)}`}
            key={`${warning.code}-${index}`}
          >
            <code className="warning__code">{warning.code}</code>
            <span>{warning.message}</span>
          </li>
        ))}
      </ul>
    </section>
  );
}
