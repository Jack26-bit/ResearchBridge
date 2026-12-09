import { List, SquaresFour } from "@phosphor-icons/react";
import * as Toast from "@radix-ui/react-toast";
import { useEffect, useRef, useState, type DragEvent, type FormEvent } from "react";
import { Link, useNavigate } from "react-router-dom";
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
import { useCompare } from "../compare/CompareContext";
import { Button } from "../components/ui/Button";
import { CatalogueCard } from "../components/ui/CatalogueCard";
import { EmptyState } from "../components/ui/EmptyState";
import { Input } from "../components/ui/Input";
import { ProgressLine } from "../components/ui/ProgressLine";
import { Skeleton } from "../components/ui/Skeleton";
import { WarningNote } from "../components/ui/WarningNote";
import { useAsync } from "../hooks/useAsync";
import { formatAuthors, humanize } from "../lib/format";

interface UploadProgress {
  paper: PaperOut;
  jobId: string;
  status: string;
  error: string | null;
}

export function LibraryPage() {
  const navigate = useNavigate();
  const compare = useCompare();
  const libraryState = useAsync(async (signal) => {
    const { envelope } = await getLibrary(signal);
    return { items: envelope.data?.items ?? [], warnings: envelope.warnings };
  }, []);

  const [viewMode, setViewMode] = useState<"cards" | "list">("cards");
  const [file, setFile] = useState<File | null>(null);
  const [dragging, setDragging] = useState(false);
  const [title, setTitle] = useState("");
  const [authors, setAuthors] = useState("");
  const [year, setYear] = useState("");
  const [uploading, setUploading] = useState(false);
  const [uploadError, setUploadError] = useState<string | null>(null);
  const [uploadWarnings, setUploadWarnings] = useState<WarningMessage[]>([]);
  const [upload, setUpload] = useState<UploadProgress | null>(null);
  const [removing, setRemoving] = useState<string | null>(null);
  const [undoItem, setUndoItem] = useState<LibraryItemOut | null>(null);
  const [toastOpen, setToastOpen] = useState(false);
  const fileInputRef = useRef<HTMLInputElement | null>(null);
  const controllerRef = useRef<AbortController | null>(null);

  useEffect(() => () => controllerRef.current?.abort(), []);

  function handleDrop(event: DragEvent<HTMLDivElement>) {
    event.preventDefault();
    setDragging(false);
    const dropped = event.dataTransfer.files?.[0];
    if (dropped) {
      setFile(dropped);
    }
  }

  async function handleUpload(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!file) {
      setUploadError("Choose or drop a PDF file to upload.");
      return;
    }
    controllerRef.current?.abort();
    const controller = new AbortController();
    controllerRef.current = controller;
    setUploading(true);
    setUploadError(null);
    setUploadWarnings([]);
    setUpload(null);

    try {
      const response = await uploadPdf(file, { title, authors, year }, controller.signal);
      const data = response.envelope.data;
      if (!data) {
        throw new ApiError("Upload returned no paper record.", { code: "BAD_RESPONSE" });
      }
      setUploadWarnings(response.envelope.warnings);
      setUpload({ paper: data.paper, jobId: data.job_id, status: "queued", error: null });
      await saveToLibrary(data.paper.id, "upload");
      libraryState.reload();

      const job = await waitForJob(data.job_id, {
        signal: controller.signal,
        intervalSeconds: data.retry_after_seconds || 3,
        onStatus: (j) => {
          setUpload((cur) => (cur ? { ...cur, status: j.status, error: j.error ?? null } : cur));
        },
      });
      setUpload((cur) => (cur ? { ...cur, status: job.status, error: job.error ?? null } : cur));
      libraryState.reload();
      setFile(null);
      setTitle("");
      setAuthors("");
      setYear("");
      if (fileInputRef.current) fileInputRef.current.value = "";
    } catch (caught) {
      if (isAbortError(caught)) return;
      const message = asApiError(caught).message;
      setUploadError(message);
      setUpload((cur) => (cur ? { ...cur, status: "failed", error: message } : cur));
    } finally {
      setUploading(false);
    }
  }

  async function handleRemove(item: LibraryItemOut) {
    setRemoving(item.paper.id);
    try {
      await removeFromLibrary(item.paper.id);
      setUndoItem(item);
      setToastOpen(true);
      libraryState.reload();
    } catch (caught) {
      setUploadError(asApiError(caught).message);
    } finally {
      setRemoving(null);
    }
  }

  async function handleUndo() {
    if (!undoItem) return;
    try {
      await saveToLibrary(undoItem.paper.id, undoItem.saved_from ?? "web");
      setToastOpen(false);
      setUndoItem(null);
      libraryState.reload();
    } catch (caught) {
      setUploadError(asApiError(caught).message);
    }
  }

  const items = libraryState.data?.items ?? [];

  return (
    <Toast.Provider swipeDirection="right">
      <div className="rb-stack rb-stack--lg">
        <header className="rb-row" style={{ justifyContent: "space-between", borderBottom: "1px solid var(--rule)", paddingBottom: 16 }}>
          <div>
            <div className="rb-small-caps muted">Collection</div>
            <h1 className="rb-display" style={{ fontSize: "clamp(2rem, 3.5vw, 2.75rem)" }}>
              Library
            </h1>
          </div>
          <div className="rb-row">
            <Button
              variant={viewMode === "cards" ? "secondary" : "quiet"}
              size="sm"
              onClick={() => setViewMode("cards")}
              aria-pressed={viewMode === "cards"}
            >
              <SquaresFour size={16} weight="light" aria-hidden="true" /> Cards
            </Button>
            <Button
              variant={viewMode === "list" ? "secondary" : "quiet"}
              size="sm"
              onClick={() => setViewMode("list")}
              aria-pressed={viewMode === "list"}
            >
              <List size={16} weight="light" aria-hidden="true" /> List
            </Button>
          </div>
        </header>

        {/* PDF Upload */}
        <section
          aria-label="Upload PDF"
          style={{
            background: "var(--surface)",
            border: "1px solid var(--rule)",
            borderRadius: "var(--radius-paper)",
            padding: 20,
          }}
        >
          <form onSubmit={handleUpload} className="rb-stack">
            <div
              onDragOver={(e) => {
                e.preventDefault();
                setDragging(true);
              }}
              onDragLeave={() => setDragging(false)}
              onDrop={handleDrop}
              style={{
                border: `1px dashed ${dragging ? "var(--oxblood)" : "var(--rule-strong)"}`,
                background: dragging ? "var(--oxblood-soft)" : "var(--bg)",
                borderRadius: "var(--radius-paper)",
                padding: "20px 16px",
                textAlign: "center",
              }}
            >
              <div className="rb-small-caps" style={{ marginBottom: 6 }}>
                {file ? `Selected: ${file.name}` : "Drop a private PDF here or choose a file"}
              </div>
              <input
                ref={fileInputRef}
                type="file"
                accept="application/pdf,.pdf"
                onChange={(e) => setFile(e.target.files?.[0] ?? null)}
                aria-label="Choose PDF file"
              />
            </div>

            <div className="rb-row">
              <div style={{ flex: "2 1 220px" }}>
                <Input
                  value={title}
                  onChange={(e) => setTitle(e.target.value)}
                  placeholder="Optional title override"
                />
              </div>
              <div style={{ flex: "2 1 200px" }}>
                <Input
                  value={authors}
                  onChange={(e) => setAuthors(e.target.value)}
                  placeholder="Optional authors"
                />
              </div>
              <div style={{ width: 110 }}>
                <Input
                  type="number"
                  value={year}
                  onChange={(e) => setYear(e.target.value)}
                  placeholder="Year"
                />
              </div>
              <Button variant="primary" type="submit" disabled={uploading}>
                {uploading ? "Uploading…" : "Upload & index"}
              </Button>
            </div>
          </form>

          {upload ? (
            <div style={{ marginTop: 16 }}>
              <div className="rb-small-caps" style={{ marginBottom: 6 }}>
                {upload.paper.title} · <span className="rb-mono">{upload.jobId.slice(0, 8)}</span>
              </div>
              <ProgressLine status={upload.status} />
            </div>
          ) : null}

          {uploadWarnings.map((w, i) => (
            <div key={i} style={{ marginTop: 12 }}>
              <WarningNote code={w.code}>{w.message}</WarningNote>
            </div>
          ))}
          {uploadError ? (
            <div style={{ marginTop: 12 }}>
              <WarningNote code="UPLOAD_ERROR" tone="danger">
                {uploadError}
              </WarningNote>
            </div>
          ) : null}
        </section>

        {libraryState.loading ? (
          <div className="rb-card-grid">
            <Skeleton height={130} />
            <Skeleton height={130} />
          </div>
        ) : null}

        {libraryState.error ? (
          <WarningNote code={libraryState.error.code} tone="danger">
            <div>{libraryState.error.message}</div>
            {libraryState.error.code === "NO_TOKEN" ? (
              <div style={{ marginTop: 8 }}>
                <Link to="/settings" className="rb-btn rb-btn--secondary rb-btn--sm">
                  Configure token
                </Link>
              </div>
            ) : null}
          </WarningNote>
        ) : null}

        {!libraryState.loading && !libraryState.error && items.length === 0 ? (
          <EmptyState
            title="Your library is empty"
            description="Search for open-access papers or drop a PDF above to start reading with verified evidence."
            action={
              <Link to="/search" className="rb-btn rb-btn--primary rb-btn--sm">
                Search papers
              </Link>
            }
          />
        ) : null}

        {!libraryState.loading && items.length > 0 && viewMode === "cards" ? (
          <div className="rb-card-grid">
            {items.map((item) => {
              const inCompare = compare.has(item.paper.id);
              return (
                <CatalogueCard
                  key={item.paper.id}
                  paper={item.paper}
                  ingestionProgress={100}
                  onOpen={() => navigate(`/papers/${item.paper.id}`)}
                  actions={
                    <>
                      <Button
                        variant="secondary"
                        size="sm"
                        onClick={() => navigate(`/papers/${item.paper.id}`)}
                      >
                        Read
                      </Button>
                      <Button
                        variant="quiet"
                        size="sm"
                        onClick={() =>
                          compare.toggle({
                            paper_id: item.paper.id,
                            title: item.paper.title,
                            year: item.paper.year,
                          })
                        }
                      >
                        {inCompare ? "In compare" : "Compare"}
                      </Button>
                      <Button
                        variant="quiet"
                        size="sm"
                        disabled={removing === item.paper.id}
                        onClick={() => void handleRemove(item)}
                      >
                        Remove
                      </Button>
                    </>
                  }
                />
              );
            })}
          </div>
        ) : null}

        {!libraryState.loading && items.length > 0 && viewMode === "list" ? (
          <div className="rb-table-wrap">
            <table className="rb-table">
              <thead>
                <tr>
                  <th>Title</th>
                  <th>Authors</th>
                  <th>Year</th>
                  <th>Access</th>
                  <th>Actions</th>
                </tr>
              </thead>
              <tbody>
                {items.map((item) => (
                  <tr key={item.paper.id}>
                    <td>
                      <Link
                        to={`/papers/${item.paper.id}`}
                        style={{ color: "var(--ink)", fontFamily: "var(--font-reading)", fontWeight: 600 }}
                      >
                        {item.paper.title}
                      </Link>
                    </td>
                    <td className="muted">{formatAuthors(item.paper.authors)}</td>
                    <td className="rb-mono">{item.paper.year ?? "—"}</td>
                    <td className="rb-small-caps">{humanize(item.paper.access_status)}</td>
                    <td>
                      <div className="rb-row">
                        <Button
                          variant="quiet"
                          size="sm"
                          disabled={removing === item.paper.id}
                          onClick={() => void handleRemove(item)}
                        >
                          Remove
                        </Button>
                      </div>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        ) : null}
      </div>

      <Toast.Root
        open={toastOpen}
        onOpenChange={setToastOpen}
        style={{
          background: "var(--surface-raised)",
          border: "1px solid var(--rule-strong)",
          borderRadius: "var(--radius)",
          padding: "12px 16px",
          boxShadow: "var(--shadow-overlay)",
          display: "flex",
          alignItems: "center",
          gap: 12,
        }}
      >
        <Toast.Description style={{ fontSize: 13 }}>
          Removed “{undoItem?.paper.title}” from library.
        </Toast.Description>
        <Toast.Action altText="Undo remove" asChild>
          <Button variant="secondary" size="sm" onClick={() => void handleUndo()}>
            Undo
          </Button>
        </Toast.Action>
      </Toast.Root>
      <Toast.Viewport
        style={{
          position: "fixed",
          bottom: 20,
          right: 20,
          zIndex: 90,
          listStyle: "none",
          margin: 0,
          padding: 0,
        }}
      />
    </Toast.Provider>
  );
}
