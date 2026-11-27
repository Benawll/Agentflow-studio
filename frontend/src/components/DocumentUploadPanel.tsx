import { useState, type FormEvent } from "react";
import { ingestFile, ingestText } from "../api/client";
import type { IngestResponse, SourceType } from "../types/agentflow";

interface DocumentUploadPanelProps {
  ingestedDocs: IngestResponse[];
  onIngested: (doc: IngestResponse) => void;
}

export function DocumentUploadPanel({
  ingestedDocs,
  onIngested,
}: DocumentUploadPanelProps) {
  const [mode, setMode] = useState<"file" | "text">("file");
  const [selectedFile, setSelectedFile] = useState<File | null>(null);
  const [title, setTitle] = useState("");
  const [content, setContent] = useState("");
  const [sourceType, setSourceType] = useState<SourceType>("markdown");
  const [isSubmitting, setIsSubmitting] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [successMessage, setSuccessMessage] = useState<string | null>(null);

  async function handleFileSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!selectedFile) {
      setError("Please select a Markdown or PDF file to upload.");
      return;
    }
    setIsSubmitting(true);
    setError(null);
    setSuccessMessage(null);
    try {
      const inferredType: SourceType = selectedFile.name
        .toLowerCase()
        .endsWith(".pdf")
        ? "pdf"
        : "markdown";
      const result = await ingestFile(selectedFile, title, inferredType);
      onIngested(result);
      setSuccessMessage(
        `Indexed "${result.title}" (${result.chunk_count} chunks).`
      );
      setSelectedFile(null);
      setTitle("");
    } catch (err) {
      setError(err instanceof Error ? err.message : "File ingestion failed.");
    } finally {
      setIsSubmitting(false);
    }
  }

  async function handleTextSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!title.trim() || !content.trim()) {
      setError("Both document title and content are required.");
      return;
    }
    setIsSubmitting(true);
    setError(null);
    setSuccessMessage(null);
    try {
      const result = await ingestText({
        title: title.trim(),
        source_type: sourceType,
        content: content.trim(),
      });
      onIngested(result);
      setSuccessMessage(
        `Indexed "${result.title}" (${result.chunk_count} chunks).`
      );
      setTitle("");
      setContent("");
    } catch (err) {
      setError(err instanceof Error ? err.message : "Text ingestion failed.");
    } finally {
      setIsSubmitting(false);
    }
  }

  return (
    <section
      aria-label="Document Ingestion"
      className="flex flex-col gap-4 rounded-2xl border border-slate-800 bg-slate-900/70 p-4"
    >
      <div className="flex items-center justify-between gap-2">
        <div>
          <h2 className="text-sm font-semibold text-white">Knowledge Base</h2>
          <p className="text-xs text-slate-400">
            Upload PDF/Markdown or paste content for hybrid indexing
          </p>
        </div>
        <div className="inline-flex rounded-lg border border-slate-800 bg-slate-950 p-0.5 text-xs">
          <button
            type="button"
            onClick={() => {
              setMode("file");
              setError(null);
            }}
            className={`rounded-md px-2.5 py-1 font-medium transition ${
              mode === "file"
                ? "bg-emerald-500/20 text-emerald-300"
                : "text-slate-400 hover:text-slate-200"
            }`}
          >
            File
          </button>
          <button
            type="button"
            onClick={() => {
              setMode("text");
              setError(null);
            }}
            className={`rounded-md px-2.5 py-1 font-medium transition ${
              mode === "text"
                ? "bg-emerald-500/20 text-emerald-300"
                : "text-slate-400 hover:text-slate-200"
            }`}
          >
            Paste
          </button>
        </div>
      </div>

      {mode === "file" ? (
        <form onSubmit={handleFileSubmit} className="flex flex-col gap-3">
          <label className="flex flex-col gap-1 text-xs text-slate-300">
            <span>Document File (.md, .txt, .pdf)</span>
            <input
              type="file"
              accept=".md,.markdown,.txt,.pdf"
              onChange={(e) => setSelectedFile(e.target.files?.[0] ?? null)}
              className="block w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-xs text-slate-200 file:mr-3 file:rounded-md file:border-0 file:bg-emerald-600 file:px-2.5 file:py-1 file:text-xs file:font-medium file:text-white hover:file:bg-emerald-500"
            />
          </label>
          <label className="flex flex-col gap-1 text-xs text-slate-300">
            <span>Custom Title (optional)</span>
            <input
              type="text"
              value={title}
              onChange={(e) => setTitle(e.target.value)}
              placeholder="e.g. Architecture Runbook"
              className="rounded-lg border border-slate-700 bg-slate-950 px-3 py-1.5 text-xs text-slate-100 placeholder:text-slate-500 focus:border-emerald-500 focus:outline-none"
            />
          </label>
          <button
            type="submit"
            disabled={isSubmitting}
            className="rounded-lg bg-emerald-600 px-3 py-2 text-xs font-semibold text-white transition hover:bg-emerald-500 disabled:cursor-not-allowed disabled:opacity-50"
          >
            {isSubmitting ? "Indexing..." : "Upload & Index"}
          </button>
        </form>
      ) : (
        <form onSubmit={handleTextSubmit} className="flex flex-col gap-3">
          <div className="grid grid-cols-3 gap-2">
            <label className="col-span-2 flex flex-col gap-1 text-xs text-slate-300">
              <span>Title</span>
              <input
                type="text"
                value={title}
                onChange={(e) => setTitle(e.target.value)}
                placeholder="e.g. RAG Guidelines"
                className="rounded-lg border border-slate-700 bg-slate-950 px-3 py-1.5 text-xs text-slate-100 placeholder:text-slate-500 focus:border-emerald-500 focus:outline-none"
              />
            </label>
            <label className="flex flex-col gap-1 text-xs text-slate-300">
              <span>Format</span>
              <select
                value={sourceType}
                onChange={(e) => setSourceType(e.target.value as SourceType)}
                className="rounded-lg border border-slate-700 bg-slate-950 px-2 py-1.5 text-xs text-slate-100 focus:border-emerald-500 focus:outline-none"
              >
                <option value="markdown">Markdown</option>
                <option value="pdf">PDF Text</option>
              </select>
            </label>
          </div>
          <label className="flex flex-col gap-1 text-xs text-slate-300">
            <span>Content</span>
            <textarea
              rows={4}
              value={content}
              onChange={(e) => setContent(e.target.value)}
              placeholder="Paste markdown or documentation text..."
              className="rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-xs text-slate-100 placeholder:text-slate-500 focus:border-emerald-500 focus:outline-none"
            />
          </label>
          <button
            type="submit"
            disabled={isSubmitting}
            className="rounded-lg bg-emerald-600 px-3 py-2 text-xs font-semibold text-white transition hover:bg-emerald-500 disabled:cursor-not-allowed disabled:opacity-50"
          >
            {isSubmitting ? "Indexing..." : "Index Text"}
          </button>
        </form>
      )}

      {error && (
        <div
          role="alert"
          className="rounded-lg border border-rose-500/30 bg-rose-500/10 px-3 py-2 text-xs text-rose-300"
        >
          {error}
        </div>
      )}

      {successMessage && (
        <div
          role="status"
          className="rounded-lg border border-emerald-500/30 bg-emerald-500/10 px-3 py-2 text-xs text-emerald-300"
        >
          {successMessage}
        </div>
      )}

      <div className="border-t border-slate-800 pt-3">
        <div className="mb-2 flex items-center justify-between text-xs text-slate-400">
          <span>Indexed in session</span>
          <span className="font-mono text-slate-300">{ingestedDocs.length}</span>
        </div>
        {ingestedDocs.length === 0 ? (
          <p className="text-xs italic text-slate-500">
            No documents indexed yet.
          </p>
        ) : (
          <ul className="flex max-h-40 flex-col gap-1.5 overflow-y-auto pr-1">
            {ingestedDocs.map((doc) => (
              <li
                key={doc.document_id}
                className="flex items-center justify-between rounded-lg border border-slate-800 bg-slate-950/70 px-2.5 py-1.5 text-xs"
              >
                <span className="truncate font-medium text-slate-200">
                  {doc.title}
                </span>
                <span className="ml-2 shrink-0 rounded bg-slate-800 px-1.5 py-0.5 font-mono text-[10px] text-slate-300">
                  {doc.chunk_count} chunks
                </span>
              </li>
            ))}
          </ul>
        )}
      </div>
    </section>
  );
}
