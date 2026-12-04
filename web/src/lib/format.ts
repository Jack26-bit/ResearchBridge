import type { Author, FutureScopeType } from "../api/types";

const SOURCE_LABELS: Record<string, string> = {
  arxiv: "arXiv",
  openalex: "OpenAlex",
  semanticscholar: "Semantic Scholar",
  crossref: "Crossref",
  upload: "Upload",
  paperswithcode: "Papers with Code",
  github: "GitHub",
};

const FUTURE_SCOPE_LABELS: Record<FutureScopeType, string> = {
  explicit_future_work: "Explicit future work",
  limitation: "Limitation",
  open_problem: "Open problem",
};

export function humanize(value: string): string {
  return value
    .replace(/[_-]+/g, " ")
    .replace(/\s+/g, " ")
    .trim()
    .replace(/\b\w/g, (letter) => letter.toUpperCase());
}

export function sourceLabel(source: string): string {
  return SOURCE_LABELS[source] ?? humanize(source);
}

export function futureScopeLabel(type: FutureScopeType): string {
  return FUTURE_SCOPE_LABELS[type] ?? humanize(type);
}

export function formatAuthors(authors: Author[] | string[]): string {
  if (!authors.length) {
    return "Unknown authors";
  }
  const names = authors
    .map((author) => (typeof author === "string" ? author : (author.name ?? "")))
    .map((name) => name.trim())
    .filter(Boolean);
  return names.length ? names.join(", ") : "Unknown authors";
}

export function formatDate(value: string): string {
  const date = new Date(value);
  if (Number.isNaN(date.getTime())) {
    return value;
  }
  return date.toLocaleDateString(undefined, {
    year: "numeric",
    month: "short",
    day: "numeric",
  });
}

export function formatStars(stars: number | null | undefined): string {
  if (stars === null || stars === undefined) {
    return "Unknown stars";
  }
  return new Intl.NumberFormat(undefined, { notation: "compact" }).format(stars) + " stars";
}

export function pluralize(count: number, singular: string, plural?: string): string {
  return `${count} ${count === 1 ? singular : (plural ?? `${singular}s`)}`;
}
