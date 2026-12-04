export type DetectionSource =
  | "arxiv"
  | "doi"
  | "semanticscholar"
  | "openreview"
  | "publisher"
  | "unknown";

export interface PageInput {
  url: string;
  documentTitle?: string;
  /** Lower-cased meta name/property mapped to every content value. */
  meta?: Record<string, string[]>;
  jsonLd?: unknown[];
  pdfLinks?: string[];
}

export interface DetectedPaper {
  supported: boolean;
  source: DetectionSource;
  pageUrl: string;
  pageTitle: string;
  title?: string;
  doi?: string;
  arxivId?: string;
  pdfUrl?: string;
  authors?: string[];
  year?: number;
  venue?: string;
  isPdf: boolean;
  reason?: string;
}

const DOI_RE = /\b10\.\d{4,9}\/[^\s?#]+/i;
const ARXIV_URL_RE = /arxiv\.org\/(?:abs|pdf|html)\/([^?#]+?)(?:\.pdf)?(?:[?#]|$)/i;
const ARXIV_DOI_RE = /10\.48550\/arxiv\.([^?#\s]+)/i;
const ARXIV_BARE_RE =
  /^(?:arxiv:)?(\d{4}\.\d{4,5}(?:v\d+)?|[a-z-]+(?:\.[a-z-]+)?\/\d{7}(?:v\d+)?)$/i;

const KNOWN_PUBLISHERS = [
  "arxiv.org",
  "nature.com",
  "science.org",
  "sciencedirect.com",
  "springer.com",
  "link.springer.com",
  "wiley.com",
  "onlinelibrary.wiley.com",
  "acm.org",
  "dl.acm.org",
  "ieee.org",
  "ieeexplore.ieee.org",
  "plos.org",
  "journals.plos.org",
  "mdpi.com",
  "frontiersin.org",
  "biorxiv.org",
  "medrxiv.org",
  "pnas.org",
  "aclanthology.org",
  "aclweb.org",
  "openaccess.thecvf.com",
  "thecvf.com",
  "neurips.cc",
  "proceedings.neurips.cc",
  "mlr.press",
  "proceedings.mlr.press",
  "jmlr.org",
  "aaai.org",
  "ijcai.org",
  "pubmed.ncbi.nlm.nih.gov",
  "ncbi.nlm.nih.gov",
  "europepmc.org",
  "researchgate.net",
  "ssrn.com",
  "tandfonline.com",
  "sagepub.com",
  "cambridge.org",
  "academic.oup.com",
  "royalsocietypublishing.org",
  "iopscience.iop.org",
  "journals.aps.org",
  "cell.com",
  "semanticscholar.org",
  "openreview.net",
  "doi.org",
  "dx.doi.org",
];

const SITE_SUFFIX_RE =
  /\s*[|\-–—]\s*(arXiv(?:\.org)?|Semantic Scholar|OpenReview|PubMed(?: Central)?|Nature|Science|Springer(?:Link)?|ACM Digital Library|IEEE Xplore|Wiley Online Library|ScienceDirect|PLOS|MDPI|Frontiers|bioRxiv|medRxiv|PNAS|ACL Anthology|ResearchGate)\s*$/i;

function safeHost(url: string): string {
  try {
    return new URL(url).hostname.toLowerCase();
  } catch {
    return "";
  }
}

function decodeEntities(value: string): string {
  return value
    .replace(/&amp;/gi, "&")
    .replace(/&lt;/gi, "<")
    .replace(/&gt;/gi, ">")
    .replace(/&quot;/gi, '"')
    .replace(/&#0?39;/gi, "'")
    .replace(/&nbsp;/gi, " ");
}

export function cleanTitle(value: string | undefined): string {
  if (!value) {
    return "";
  }
  return decodeEntities(value).replace(/\s+/g, " ").trim().replace(SITE_SUFFIX_RE, "").trim();
}

export function normalizeTitle(value: string): string {
  return value
    .normalize("NFKD")
    .replace(/[\u0300-\u036f]/g, "")
    .toLowerCase()
    .replace(/&/g, " and ")
    .replace(/[^a-z0-9]+/g, " ")
    .trim();
}

function cleanArxiv(value: string): string | undefined {
  const cleaned = value
    .trim()
    .replace(/^arxiv:\s*/i, "")
    .replace(/\.pdf$/i, "")
    .trim();
  if (/^\d{4}\.\d{4,5}(?:v\d+)?$/.test(cleaned)) {
    return cleaned;
  }
  if (/^[a-z-]+(?:\.[a-z-]+)?\/\d{7}(?:v\d+)?$/i.test(cleaned)) {
    return cleaned;
  }
  return undefined;
}

export function extractArxivId(value: string | undefined | null): string | undefined {
  if (!value) {
    return undefined;
  }
  const urlMatch = value.match(ARXIV_URL_RE);
  if (urlMatch) {
    return cleanArxiv(urlMatch[1]);
  }
  const doiMatch = value.match(ARXIV_DOI_RE);
  if (doiMatch) {
    return cleanArxiv(doiMatch[1]);
  }
  const bare = value.trim().match(ARXIV_BARE_RE);
  return bare ? cleanArxiv(bare[1]) : undefined;
}

export function normalizeDoi(value: string | undefined | null): string | undefined {
  if (!value) {
    return undefined;
  }
  let candidate = value.trim();
  try {
    candidate = decodeURIComponent(candidate);
  } catch {
    // Keep the original string when it is not valid percent-encoding.
  }
  candidate = candidate
    .replace(/^https?:\/\/(?:dx\.)?doi\.org\//i, "")
    .replace(/^doi:\s*/i, "");
  const match = candidate.match(DOI_RE);
  return match ? match[0].replace(/[.,;]+$/, "").toLowerCase() : undefined;
}

export function isPdfUrl(url: string): boolean {
  try {
    const parsed = new URL(url);
    return (
      /\.pdf$/i.test(parsed.pathname) ||
      /\/pdf\/?$/i.test(parsed.pathname) ||
      /\/pdf\//i.test(parsed.pathname)
    );
  } catch {
    return /\.pdf(?:[?#]|$)/i.test(url);
  }
}

function isKnownPublisher(host: string): boolean {
  return KNOWN_PUBLISHERS.some((domain) => host === domain || host.endsWith(`.${domain}`));
}

function firstMeta(meta: Record<string, string[]>, keys: string[]): string | undefined {
  for (const key of keys) {
    const values = meta[key];
    const found = values?.find((value) => value.trim().length > 0);
    if (found) {
      return found.trim();
    }
  }
  return undefined;
}

function allMeta(meta: Record<string, string[]>, keys: string[]): string[] {
  const values: string[] = [];
  for (const key of keys) {
    for (const value of meta[key] ?? []) {
      const cleaned = decodeEntities(value).replace(/\s+/g, " ").trim();
      if (cleaned && !values.includes(cleaned)) {
        values.push(cleaned);
      }
    }
  }
  return values;
}

function parseYear(value: string | undefined): number | undefined {
  if (!value) {
    return undefined;
  }
  const match = value.match(/(?:19|20)\d{2}/);
  return match ? Number(match[0]) : undefined;
}

function findArticleJsonLd(entries: unknown[]): Record<string, unknown> | null {
  const visit = (value: unknown, depth: number): Record<string, unknown> | null => {
    if (depth > 4 || value === null || value === undefined) {
      return null;
    }
    if (Array.isArray(value)) {
      for (const item of value) {
        const found = visit(item, depth + 1);
        if (found) {
          return found;
        }
      }
      return null;
    }
    if (typeof value !== "object") {
      return null;
    }
    const record = value as Record<string, unknown>;
    if (Array.isArray(record["@graph"])) {
      const found = visit(record["@graph"], depth + 1);
      if (found) {
        return found;
      }
    }
    const types = Array.isArray(record["@type"]) ? record["@type"] : [record["@type"]];
    const isArticle = types.some(
      (type) =>
        typeof type === "string" &&
        /(?:ScholarlyArticle|MedicalScholarlyArticle|Article|CreativeWork)$/i.test(type),
    );
    return isArticle ? record : null;
  };

  for (const entry of entries) {
    const found = visit(entry, 0);
    if (found) {
      return found;
    }
  }
  return null;
}

function jsonString(record: Record<string, unknown> | null, key: string): string | undefined {
  const value = record?.[key];
  return typeof value === "string" ? value : undefined;
}

function jsonDoi(record: Record<string, unknown> | null): string | undefined {
  if (!record) {
    return undefined;
  }
  const candidates: unknown[] = [record.doi, record.identifier, record.sameAs];
  for (const candidate of candidates) {
    if (typeof candidate === "string") {
      const doi = normalizeDoi(candidate);
      if (doi) {
        return doi;
      }
    } else if (Array.isArray(candidate)) {
      for (const item of candidate) {
        if (typeof item === "string") {
          const doi = normalizeDoi(item);
          if (doi) {
            return doi;
          }
        } else if (item && typeof item === "object") {
          const value = (item as Record<string, unknown>).value;
          if (typeof value === "string") {
            const doi = normalizeDoi(value);
            if (doi) {
              return doi;
            }
          }
        }
      }
    } else if (candidate && typeof candidate === "object") {
      const value = (candidate as Record<string, unknown>).value;
      if (typeof value === "string") {
        const doi = normalizeDoi(value);
        if (doi) {
          return doi;
        }
      }
    }
  }
  return undefined;
}

function jsonAuthors(record: Record<string, unknown> | null): string[] | undefined {
  if (!record) {
    return undefined;
  }
  const raw = record.author;
  const entries = Array.isArray(raw) ? raw : raw ? [raw] : [];
  const names: string[] = [];
  for (const entry of entries) {
    if (typeof entry === "string") {
      names.push(entry);
    } else if (entry && typeof entry === "object") {
      const name = (entry as Record<string, unknown>).name;
      if (typeof name === "string") {
        names.push(name);
      }
    }
  }
  return names.length ? names : undefined;
}

function jsonYear(record: Record<string, unknown> | null): number | undefined {
  const date = jsonString(record, "datePublished");
  return parseYear(date);
}

function jsonVenue(record: Record<string, unknown> | null): string | undefined {
  if (!record) {
    return undefined;
  }
  const part = record.isPartOf;
  if (part && typeof part === "object" && !Array.isArray(part)) {
    const name = (part as Record<string, unknown>).name;
    if (typeof name === "string") {
      return name;
    }
  }
  const publisher = record.publisher;
  if (publisher && typeof publisher === "object" && !Array.isArray(publisher)) {
    const name = (publisher as Record<string, unknown>).name;
    if (typeof name === "string") {
      return name;
    }
  }
  return undefined;
}

export function detectPaper(input: PageInput): DetectedPaper {
  const url = input.url || "";
  const host = safeHost(url);
  const meta = input.meta ?? {};
  const article = findArticleJsonLd(input.jsonLd ?? []);

  const title = cleanTitle(
    firstMeta(meta, ["citation_title", "dc.title", "dcterms.title", "og:title"]) ||
      jsonString(article, "headline") ||
      jsonString(article, "name") ||
      input.documentTitle ||
      "",
  );

  const doi =
    normalizeDoi(firstMeta(meta, ["citation_doi", "dc.identifier.doi", "doi"])) ??
    normalizeDoi(firstMeta(meta, ["dc.identifier"])) ??
    extractDoiFromUrl(url) ??
    jsonDoi(article);

  const arxivId =
    extractArxivId(firstMeta(meta, ["citation_arxiv_id", "arxiv_id"])) ??
    extractArxivId(url) ??
    (doi ? extractArxivId(doi) : undefined);

  const pdfUrl =
    firstMeta(meta, ["citation_pdf_url"]) ||
    input.pdfLinks?.find((link) => isPdfUrl(link)) ||
    (isPdfUrl(url) ? url : undefined);

  const authors = allMeta(meta, ["citation_author", "dc.creator", "dcterms.creator"]);
  const year =
    parseYear(
      firstMeta(meta, [
        "citation_publication_date",
        "citation_date",
        "dc.date",
        "article:published_time",
      ]),
    ) ?? jsonYear(article);
  const venue = firstMeta(meta, [
    "citation_journal_title",
    "citation_conference_title",
    "citation_dissertation_institution",
    "prism.publicationname",
  ]);

  let source: DetectionSource = "unknown";
  if (host === "arxiv.org" || host.endsWith(".arxiv.org") || arxivId) {
    source = "arxiv";
  } else if (host === "doi.org" || host === "dx.doi.org" || doi) {
    source = "doi";
  } else if (host.endsWith("semanticscholar.org")) {
    source = "semanticscholar";
  } else if (host.endsWith("openreview.net")) {
    source = "openreview";
  } else if (title && (pdfUrl || isKnownPublisher(host))) {
    source = "publisher";
  }

  const isPdf = isPdfUrl(url);
  const titleResolvable =
    title.length >= 3 &&
    (source === "semanticscholar" ||
      source === "openreview" ||
      source === "publisher" ||
      isPdf);
  const supported = Boolean(arxivId || doi || titleResolvable);

  return {
    supported,
    source,
    pageUrl: url,
    pageTitle: input.documentTitle || title || url,
    title: title || undefined,
    doi,
    arxivId,
    pdfUrl,
    authors: authors.length ? authors : jsonAuthors(article),
    year,
    venue: venue || jsonVenue(article),
    isPdf,
    reason: supported
      ? undefined
      : "No arXiv id, DOI or citation metadata was found on this page.",
  };
}

function extractDoiFromUrl(url: string): string | undefined {
  return normalizeDoi(url);
}
