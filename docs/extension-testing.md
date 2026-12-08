# Chrome extension manual test checklist

> **Status:** `manual — not run` (unpacked Chrome extension loading is not available in the automated browser environment).

Prompt 11 asks for a loadable unpacked Manifest V3 extension that can save an
arXiv paper and make it retrievable through the MCP server. Run this checklist
against a local backend. Record the date, Chrome version and API commit next to
each run.

## 0. Prerequisites

- Docker Desktop is running and the database is healthy:
  `docker compose up -d db`
- The API is running from `backend/`:
  `.\.venv\Scripts\uvicorn app.main:app --reload --port 8000`
- A demo token exists. From `backend/`:
  `.\.venv\Scripts\python -m app.scripts.seed_demo`
- The MCP server is configured with the same `RESEARCHBRIDGE_API_TOKEN`.
- Node.js 20.19+ is installed.

## 1. Build and load the extension

```powershell
cd extension
npm install
npm run typecheck
npm run build
```

1. Open `chrome://extensions`.
2. Enable **Developer mode**.
3. Choose **Load unpacked** and select `extension/dist` (not `extension/`).
4. Pin ResearchBridge to the toolbar.
5. Open the service worker console from the extension card and confirm there
   are no start-up errors.

Expected: the extension loads without a manifest error and the toolbar icon is
visible.

## 2. Permissions and privacy review

1. On the extension card, open **Details → Site access**.
2. Confirm the required permissions are `activeTab`, `storage` and `sidePanel`.
3. Confirm host access is limited to localhost and the supported paper sites
   listed in `extension/public/manifest.json`.
4. Confirm no `tabs`, `history`, `scripting`, `webRequest` or `<all_urls>`
   permission is granted at install time.
5. Confirm the optional host permission is requested only after entering a
   non-localhost HTTPS API base URL in Settings.

Expected: no browsing-history permission, no all-sites access at install, and
the token is stored in `chrome.storage.local`, never in page context.

## 3. Configure the API

1. Open the side panel from the toolbar popup (**Open side panel**) or from the
   side-panel button in Chrome.
2. Open **Settings**.
3. Enter `http://localhost:8000` and the token printed by `seed_demo`.
4. Click **Save and test connection**.
5. Approve the optional host permission prompt only if Chrome shows one for a
   custom origin.

Expected: "Connected to http://localhost:8000. The library returned N saved
papers." The header badge changes to **Token set**. The token field is cleared
after saving.

Negative check: clear the token, then try **Save to library** on a paper.
Expected: a clear `NO_TOKEN` error with an **Open settings** action. No request
is sent without a token.

## 4. Detection on supported pages

For each page below, open the side panel and confirm the paper card appears.
Detection is local; the API is not called until **Load paper**, **Save to
library** or another action.

| Page | Expected detection |
| --- | --- |
| `https://arxiv.org/abs/1706.03762` | arXiv badge, title "Attention Is All You Need", arXiv id, authors, year, PDF link |
| `https://arxiv.org/pdf/1706.03762` | arXiv badge from the URL, PDF link, no viewer scraping |
| `https://doi.org/10.1145/3292500.3330701` | DOI badge and DOI value |
| A Semantic Scholar paper page | Semantic Scholar badge; DOI/arXiv if present, otherwise exact-title fallback |
| An OpenReview forum page | OpenReview badge; DOI/arXiv if present, otherwise exact-title fallback |
| A Nature/PLOS/Springer page with `citation_title` and `citation_doi` | Publisher or DOI badge, title, DOI, PDF link if exposed |
| `https://example.com/` | **Unsupported page** message |

Timing: open the side panel and confirm the paper card is visible within about
2 seconds of the page finishing load. Repeat on a cold service worker.

Unsupported-page check:

1. Open `https://example.com/`.
2. Open the side panel and the popup.
3. Confirm both show an unsupported-page message.
4. In the service worker DevTools **Network** tab, confirm no `/v1/` request was
   made.

## 5. Load, summary and evidence

1. On the arXiv abstract page, click **Load paper**.
2. Confirm the paper card shows the ResearchBridge paper id and **Full text** or
   **Abstract only** access status.
3. Open the **Summary** tab and wait for the extraction.
4. Switch between **Skim**, **Understand** and **Reproduce**.
5. Hover an evidence trigger and click it.
6. Confirm every found field shows a published/AI-suggested badge, confidence,
   section and page, and a source link.
7. Find a field the paper does not report and confirm it says **Not reported**
   with no invented value.
8. Confirm warnings from the envelope are shown, not hidden.

Expected: the extension renders the same badges, evidence panel and warnings as
the web app, using the shared `shared/components` code.

## 6. Save to library and retrieve through MCP (acceptance)

1. Click **Save to library**.
2. Confirm a success notice and a **Saved** badge.
3. In the web app at `http://localhost:5173`, open **Library** and confirm the
   paper is present.
4. In Claude Code (or another configured MCP client), ask:
   `Use ResearchBridge to list my library and confirm Attention Is All You Need is there.`
5. Confirm the result comes from `library://papers` or `search_papers`.
6. Note the elapsed time from the Save click to the MCP result.

Expected: the paper is retrievable within 60 seconds. The save uses
`saved_from="extension"`.

## 7. Ask with evidence

1. Open the **Ask** tab.
2. Ask: `Which baseline does the method outperform, and by how much?`
3. Confirm the answer is marked **AI suggested** and every claim links to
   evidence.
4. Ask a question the indexed text cannot answer.
5. Confirm the answer is **Not reported** with no invented text.

## 8. Highlight to explain

1. Select a sentence on the paper page.
2. In the **Ask** tab, click **Explain highlighted text**.
3. Confirm the answer is grounded in the paper and shows evidence.
4. Select an equation (for example a line containing `=`, `∑` or `\frac`).
5. Click **Explain highlighted text** again.
6. Confirm the equation card shows the explanation, each symbol, whether it is
   defined in the paper, and symbol evidence. Undefined symbols must say **Not
   defined in paper**, not be guessed.

Expected: selection is read by the content script only after the button click.
Nothing is sent to the API until the explanation request starts.

## 9. Future scope and agent handoff

1. Open the **Future scope** tab.
2. Toggle **Include limitations** and confirm the items regroup.
3. Confirm each item has a type, confidence, provenance and evidence.
4. Click **Copy agent-ready prompt**.
5. Paste into a text editor and confirm it contains the paper id and the MCP
   tool names `extract_future_scope`, `find_research_gaps` and
   `suggest_improvements`.
6. Paste the prompt into Claude Code and run it.
7. Confirm the agent calls the MCP tools and keeps evidence/provenance intact.

Expected: the extension cannot push to the agent directly; the clipboard
handoff is explicit and agent-ready. If the clipboard is unavailable, the
preview is shown for manual copy.

## 10. Code tab

1. Open the **Code** tab.
2. Confirm only repositories linked from the paper, its source pages or Papers
   with Code are listed.
3. Confirm each repository has a source/provenance badge and a link.
4. For a paper with no linked repository, confirm the empty state says no
   repository was guessed.

## 11. Compare tray and merged future scope

1. Load a second paper and click **Add to compare**.
2. Open the **Compare** tab and confirm both papers are in the tray.
3. Add a third paper, remove one, and confirm the tray count stays at or below
   6.
4. Choose aspects and click **Compare papers**.
5. Confirm the matrix shows values with evidence and **Not reported** cells.
6. Confirm the comparison summary is AI suggested with evidence.
7. Confirm **Merged future scope** aggregates verified gaps across the tray and
   labels each item with its paper title.
8. Remove a paper and confirm the "tray changed" notice appears until the
   comparison is rerun.

## 12. Popup quick save

1. On an arXiv page, click the toolbar icon.
2. Confirm the popup shows the title, identifier and token status.
3. Click **Save to library**.
4. Confirm the success message.
5. Click **Open side panel** and confirm it opens on the current paper.
6. Click **Settings** and confirm the side panel opens on Settings.

## 13. PDF handling

1. Open an arXiv PDF URL directly.
2. Open the side panel and confirm the paper is detected from the URL.
3. Click **Load paper**.
4. Confirm the request sends the PDF URL or arXiv id to the backend and does not
   scrape Chrome's PDF viewer.
5. Confirm summary/evidence work after ingestion.

Expected: no DOM scraping of the PDF viewer; the backend downloads and indexes
the open-access PDF.

## 14. Custom API origin and CORS

1. In Settings, enter a non-localhost HTTPS origin that serves the API.
2. Save and approve the origin permission prompt.
3. Confirm **Save and test connection** succeeds.
4. Confirm the backend allows the extension origin via
   `CORS_ORIGIN_REGEX=chrome-extension://[a-p]{32}` (or an explicit
   `CORS_ORIGINS` entry).
5. Deny the permission prompt and confirm Settings shows a clear error and
   does not save the origin.
6. Enter a remote `http://` origin and confirm Settings rejects it without
   saving or sending the token.

## 15. Cleanup

1. Click **Clear token** and confirm the header badge returns to **No token**.
2. Remove the unpacked extension from `chrome://extensions`.
3. Confirm no token remains in `chrome.storage.local` (the extension is
   removed) and no token was ever written to the page.

## Known limitations

- Publisher detection is limited to the sites declared in the manifest. A
  publisher not in the list is reported as unsupported rather than injecting a
  content script everywhere.
- Title-only fallback accepts only an exact normalized title match. Ambiguous
  or fuzzy matches fail with a clear error instead of saving the wrong paper.
- The extension cannot push to an agent directly; it copies a Markdown prompt
  for the user to paste into an MCP client.
- The token is stored as plaintext in `chrome.storage.local`, protected by the
  browser profile. Use a dedicated profile and a local demo token.
- The side panel requires Chrome 116+.
- A live end-to-end run needs Docker/PostgreSQL, the API, an LLM provider (or
  `LLM_PROVIDER=extractive`) and a valid token. Static typecheck and production
  build do not prove live academic-source or MCP behaviour.
