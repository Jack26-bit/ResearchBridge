import { detectPaper, type DetectedPaper } from "../shared/detection";
import type {
  ContentMessage,
  DetectPageResponse,
  SelectionResponse,
} from "../shared/protocol";

/**
 * Detection is entirely local. The content script never sends the page URL or
 * page text to the backend; it only answers an explicit request from the
 * extension UI. The background worker sends a URL to the API only after the
 * user clicks Load, Save, Ask, or another action.
 */
function collectMeta(): Record<string, string[]> {
  const values: Record<string, string[]> = {};
  for (const element of Array.from(document.querySelectorAll("meta[name], meta[property]"))) {
    const key = (
      element.getAttribute("name") ||
      element.getAttribute("property") ||
      ""
    )
      .trim()
      .toLowerCase();
    const content = element.getAttribute("content")?.trim();
    if (!key || !content) {
      continue;
    }
    (values[key] ??= []).push(content);
  }
  return values;
}

function collectJsonLd(): unknown[] {
  const entries: unknown[] = [];
  for (const script of Array.from(
    document.querySelectorAll('script[type="application/ld+json"]'),
  )) {
    const text = script.textContent?.trim();
    if (!text) {
      continue;
    }
    try {
      entries.push(JSON.parse(text) as unknown);
    } catch {
      // A malformed JSON-LD block is ignored; citation_* meta tags still work.
    }
  }
  return entries;
}

function collectPdfLinks(): string[] {
  const links: string[] = [];
  for (const element of Array.from(
    document.querySelectorAll<HTMLLinkElement>(
      'link[rel="alternate"][type="application/pdf"], link[type="application/pdf"]',
    ),
  )) {
    if (element.href) {
      links.push(element.href);
    }
  }
  return links;
}

function detect(): DetectedPaper {
  return detectPaper({
    url: window.location.href,
    documentTitle: document.title,
    meta: collectMeta(),
    jsonLd: collectJsonLd(),
    pdfLinks: collectPdfLinks(),
  });
}

chrome.runtime.onMessage.addListener(
  (message: ContentMessage, _sender, sendResponse: (response: unknown) => void) => {
    if (message?.type === "DETECT_PAGE") {
      sendResponse({ detected: detect() } satisfies DetectPageResponse);
      return false;
    }
    if (message?.type === "GET_SELECTION") {
      const selection = window.getSelection()?.toString().trim() ?? "";
      sendResponse({ selection } satisfies SelectionResponse);
      return false;
    }
    return false;
  },
);
