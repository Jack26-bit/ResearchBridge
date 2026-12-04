import { useEffect, useRef, useState, type FormEvent } from "react";
import { Link } from "react-router-dom";
import {
  ApiError,
  asApiError,
  getLibrary,
  isAbortError,
  removeFromLibrary,
  saveToLibrary,
  uploadPdf,
  waitForJob,
} from "../api/client";
import type { LibraryItemOut, PaperOut, WarningMessage } from "../api/types";
import { AccessBadge, Badge, SourceBadge } from "../components/Badge";
import {
  EmptyState,
  ErrorState,
  InlineNotice,
  LoadingState,
} from "../components/States";
import { WarningList } from "../components/WarningList";
import { useCompare } from "../compare/CompareContext";
import { useAsync } from "../hooks/useAsync";
import { formatAuthors, formatDate, humanize } from "../lib/format";

interface UploadProgress {
  paper: PaperOut;
  jobId: string;
  status: string;
  error: string | null;
}

const STATUS_LABELS: Record<string, string> = {
  queued: "Queued",
  running: "Indexing",
  done: "Ready",
  failed: "Failed",
};

function uploadStatusTone(status: string): "info" | "warning" | "success" | "danger" {
  if (status === "done") {
    return "success";
  }
  if (status === "failed") {
    return "danger";
  }
  if (status === "running") {
    return "warning";
  }
  return "info";
}

export function LibraryPage() {
  const compare = useCompare();
  const libraryState = useAsync(async (signal) => {
    const { envelope } = await getLibrary(signal);
    return { items: envelope.data?.items ?? [], warnings: envelope.warnings };
  }, []);

  const [file, setFile] = useState<File | null>(null);
  const [title, setTitle] = useState("");
  const [authors, setAuthors] = useState("");
  const [year, setYear] = useState("");
  const [doi, setDoi] = useState("");
  const [arxivId, setArxivId] = useState("");
  const [saveAfterUpload, setSaveAfterUpload] = useState(true);
  const [uploading, setUploading] = useState(false);
  const [uploadError, setUploadError] = useState<string | null>(null);
  const [uploadWarnings, setUploadWarnings] = useState<WarningMessage[]>([]);
  const [upload, setUpload] = useState<UploadProgress | null>(null);
  const [confirming, setConfirming] = useState<string | null>(null);
  const [removing, setRemoving] = useState<string | null>(null);
  const [removeError, setRemoveError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);
  const fileInputRef = useRef<HTMLInputElement | null>(null);
  const controllerRef = useRef<AbortController | null>(null);

  useEffect(() => {
    return () => controllerRef.current?.abort();
  }, []);

  async function handleUpload(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!file) {
      setUploadError("Choose a PDF file to upload.");
      return;
    }

    controllerRef.current?.abort();
    const controller = new AbortController();
    controllerRef.current = controller;
    setUploading(true);
    setUploadError(null);
    setUploadWarnings([]);
    setUpload(null);
    setNotice(null);

    try {
      const response = await uploadPdf(
        file,
        { title, authors, year, doi, arxiv_id: arxivId },
        controller.signal,
      );
      const data = response.envelope.data;
      if (!data) {
        throw new ApiError("The upload returned no paper record.", { code: "BAD_RESPONSE" });
      }
      setUploadWarnings(response.envelope.warnings);
      setUpload({
        paper: data.paper,
        jobId: data.job_id,
        status: "queued",
        error: null,
      });
      libraryState.reload();

      if (saveAfterUpload) {
        try {
          await saveToLibrary(data.paper.id, "upload");
          libraryState.reload();
        } catch (caught) {
          setUploadError(asApiError(caught).message);
        }
      }

      const job = await waitForJob(data.job_id, {
        signal: controller.signal,
        intervalSeconds: data.retry_after_seconds || 3,
        onStatus: (job) => {
          setUpload((current) =>
            current
              ? { ...current, status: job.status, error: job.error ?? null }
              : current,
          );
        },
      });
      setUpload((current) =>
        current ? { ...current, status: job.status, error: job.error ?? null } : current,
      );
      libraryState.reload();
      setFile(null);
      setTitle("");
      setAuthors("");
      setYear("");
      setDoi("");
      setArxivId("");
      if (fileInputRef.current) {
        fileInputRef.current.value = "";
      }
    } catch (caught) {
      if (isAbortError(caught)) {
        return;
      }
      const message = asApiError(caught).message;
      setUploadError(message);
      setUpload((current) =>
        current ? { ...current, status: "failed", error: message } : current,
      );
    } finally {
      setUploading(false);
    }
  }

  async function handleRemove(paperId: string) {
    setRemoving(paperId);
    setRemoveError(null);
    try {
      await removeFromLibrary(paperId);
      setConfirming(null);
      libraryState.reload();
    } catch (caught) {
      setRemoveError(asApiError(caught).message);
    } finally {
      setRemoving(null);
    }
  }

  function handleCompare(item: LibraryItemOut) {
    const outcome = compare.toggle({
      paper_id: item.paper.id,
      title: item.paper.title,
      year: item.paper.year,
    });
    if (outcome === "full") {
      setNotice(`Compare supports up to ${compare.max} papers. Remove one before adding another.`);
    } else {
      setNotice(null);
    }
  }

  const items = libraryState.data?.items ?? [];

  return (
    <div className="page">
      <header className="page-header">
        <div>
          <p className="eyebrow">Collect</p>
          <h1>Your library</h1>
          <p className="page-header__lede">
            Saved papers and private PDF uploads share the same library that the MCP server and
            extension use.
          </p>
        </div>
        <Link className="button button--secondary" to="/search">
          Search papers
        </Link>
      </header>

      {notice ? <InlineNotice tone="warning">{notice}</InlineNotice> : null}

      <section className="card upload-panel" aria-labelledby="upload-heading">
        <div className="section-heading">
          <h2 id="upload-heading">Upload a PDF</h2>
          <span className="hint">Open access or your own copy · up to 25 MB</span>
        </div>

        <form className="form-grid" onSubmit={handleUpload}>
          <div className="field field--full">
            <label htmlFor="upload-file">PDF file</label>
            <input
              id="upload-file"
              ref={fileInputRef}
              type="file"
              accept="application/pdf,.pdf"
              onChange={(event) => setFile(event.target.files?.[0] ?? null)}
              required
            />
          </div>
          <div className="field">
            <label htmlFor="upload-title">Title (optional)</label>
            <input
              id="upload-title"
              value={title}
              onChange={(event) => setTitle(event.target.value)}
              placeholder="Taken from the PDF or filename"
            />
          </div>
          <div className="field">
            <label htmlFor="upload-authors">Authors (optional)</label>
            <input
              id="upload-authors"
              value={authors}
              onChange={(event) => setAuthors(event.target.value)}
              placeholder="Separate with commas"
            />
          </div>
          <div className="field">
            <label htmlFor="upload-year">Year (optional)</label>
            <input
              id="upload-year"
              type="number"
              min={1900}
              max={2100}
              value={year}
              onChange={(event) => setYear(event.target.value)}
              placeholder="e.g. 2024"
            />
          </div>
          <div className="field">
            <label htmlFor="upload-doi">DOI (optional)</label>
            <input
              id="upload-doi"
              value={doi}
              onChange={(event) => setDoi(event.target.value)}
              placeholder="10.1234/example"
            />
          </div>
          <div className="field">
            <label htmlFor="upload-arxiv">arXiv id (optional)</label>
            <input
              id="upload-arxiv"
              value={arxivId}
              onChange={(event) => setArxivId(event.target.value)}
              placeholder="2401.12345"
            />
          </div>
          <label className="checkbox field--full">
            <input
              type="checkbox"
              checked={saveAfterUpload}
              onChange={(event) => setSaveAfterUpload(event.target.checked)}
            />
            <span>Save the uploaded paper to my library</span>
          </label>
          <div className="field--full form-actions">
            <button className="button button--primary" type="submit" disabled={uploading}>
              {uploading ? "Uploading and indexing…" : "Upload PDF"}
            </button>
            <span className="hint">
              Uploaded PDFs are visible only to your account and are indexed for full-text tools.
            </span>
          </div>
        </form>

        {uploadError ? (
          <p className="form-error" role="alert">
            {uploadError}
          </p>
        ) : null}
        <WarningList warnings={uploadWarnings} />

        {upload ? (
          <div className="upload-status" role="status" aria-live="polite">
            <div>
              <p className="upload-status__label">Ingestion status</p>
              <p className="upload-status__title">{upload.paper.title}</p>
            </div>
            <div className="badge-row">
              <Badge tone={uploadStatusTone(upload.status)}>
                {STATUS_LABELS[upload.status] ?? humanize(upload.status)}
              </Badge>
              {uploading && upload.status !== "done" && upload.status !== "failed" ? (
                <span className="spinner spinner--small" aria-hidden="true" />
              ) : null}
              {upload.status === "done" ? (
                <Link className="text-link" to={`/papers/${upload.paper.id}`}>
                  Open paper →
                </Link>
              ) : null}
            </div>
            {upload.error ? <p className="form-error">{upload.error}</p> : null}
          </div>
        ) : null}
      </section>

      <section aria-labelledby="saved-heading">
        <div className="section-heading">
          <h2 id="saved-heading">Saved papers</h2>
          {libraryState.data ? (
            <span className="section-heading__count">{items.length}</span>
          ) : null}
        </div>

        {libraryState.loading ? <LoadingState label="Loading your library…" /> : null}
        {libraryState.error ? (
          <ErrorState
            error={libraryState.error}
            title="Your library could not be loaded"
            onRetry={libraryState.reload}
          />
        ) : null}

        {!libraryState.loading && !libraryState.error ? (
          <>
            <WarningList warnings={libraryState.data?.warnings ?? []} />
            {removeError ? (
              <InlineNotice tone="danger">{removeError}</InlineNotice>
            ) : null}
            {items.length === 0 ? (
              <EmptyState
                title="Nothing saved yet"
                action={
                  <Link className="button button--primary" to="/search">
                    Find a paper
                  </Link>
                }
              >
                Save papers from search, the paper view or the Chrome extension and they will
                appear here.
              </EmptyState>
            ) : (
              <div className="library-list">
                {items.map((item) => {
                  const inCompare = compare.has(item.paper.id);
                  return (
                    <article className="library-card" key={item.paper.id}>
                      <div className="library-card__main">
                        <div className="badge-row">
                          <SourceBadge source={item.paper.source} />
                          <AccessBadge status={item.paper.access_status} />
                          {item.saved_from ? (
                            <Badge tone="neutral">Saved from {humanize(item.saved_from)}</Badge>
                          ) : null}
                        </div>
                        <h3>
                          <Link to={`/papers/${item.paper.id}`}>{item.paper.title}</Link>
                        </h3>
                        <p className="paper-card__authors">{formatAuthors(item.paper.authors)}</p>
                        <p className="hint">
                          {[item.paper.year, item.paper.venue].filter(Boolean).join(" · ") ||
                            "Year and venue not reported"}{" "}
                          · Saved {formatDate(item.saved_at)}
                        </p>
                        {item.notes ? <p className="library-card__notes">{item.notes}</p> : null}
                      </div>
                      <div className="library-card__actions">
                        <Link
                          className="button button--primary button--small"
                          to={`/papers/${item.paper.id}`}
                        >
                          Open
                        </Link>
                        <button
                          type="button"
                          className={`button button--ghost button--small${inCompare ? " is-active" : ""}`}
                          aria-pressed={inCompare}
                          onClick={() => handleCompare(item)}
                        >
                          {inCompare ? "In compare" : "Compare"}
                        </button>
                        {confirming === item.paper.id ? (
                          <span className="confirm-row">
                            <span className="hint">Remove?</span>
                            <button
                              type="button"
                              className="button button--danger button--small"
                              onClick={() => void handleRemove(item.paper.id)}
                              disabled={removing === item.paper.id}
                            >
                              {removing === item.paper.id ? "Removing…" : "Yes, remove"}
                            </button>
                            <button
                              type="button"
                              className="button button--ghost button--small"
                              onClick={() => setConfirming(null)}
                            >
                              Cancel
                            </button>
                          </span>
                        ) : (
                          <button
                            type="button"
                            className="button button--ghost button--small"
                            onClick={() => setConfirming(item.paper.id)}
                          >
                            Remove
                          </button>
                        )}
                      </div>
                    </article>
                  );
                })}
              </div>
            )}
          </>
        ) : null}
      </section>
    </div>
  );
}
