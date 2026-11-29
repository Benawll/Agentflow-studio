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
      className="flex flex-col gap-4 rounded-xl border border-slate-200 bg-white p-4 shadow-xs dark:border-zinc-800 dark:bg-zinc-900"
    >
      <div className="flex items-start justify-between gap-2">
        <div>
          <h2 className="text-sm font-semibold text-slate-900 dark:text-zinc-100">
            Knowledge Base
          </h2>
          <p className="mt-0.5 text-xs text-slate-500 dark:text-zinc-400">
            Index PDF or Markdown for hybrid retrieval
          </p>
        </div>
        <div className="inline-flex shrink-0 rounded-lg border border-slate-200 bg-slate-100 p-0.5 text-xs dark:border-zinc-700 dark:bg-zinc-800">
          <button
            type="button"
            onClick={() => {
              setMode("file");
              setError(null);
            }}
            className={`rounded-md px-2.5 py-1 font-medium transition ${
              mode === "file"
                ? "bg-white text-slate-900 shadow-xs dark:bg-zinc-900 dark:text-zinc-100"
                : "text-slate-600 hover:text-slate-900 dark:text-zinc-400 dark:hover:text-zinc-200"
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
                ? "bg-white text-slate-900 shadow-xs dark:bg-zinc-900 dark:text-zinc-100"
                : "text-slate-600 hover:text-slate-900 dark:text-zinc-400 dark:hover:text-zinc-200"
            }`}
          >
            Paste
          </button>
        </div>
      </div>

      {mode === "file" ? (
        <form onSubmit={handleFileSubmit} className="flex flex-col gap-3">
          <label className="flex flex-col gap-1.5 text-xs font-medium text-slate-700 dark:text-zinc-300">
            <span>Document File (.md, .txt, .pdf)</span>
            <input
              type="file"
              accept=".md,.markdown,.txt,.pdf"
              onChange={(e) => setSelectedFile(e.target.files?.[0] ?? null)}
              className="block w-full rounded-lg border border-slate-200 bg-slate-50 px-2.5 py-2 text-xs text-slate-700 file:mr-3 file:rounded-md file:border file:border-slate-300 file:bg-white file:px-2.5 file:py-1 file:text-xs file:font-medium file:text-slate-800 hover:file:bg-slate-100 focus:border-blue-600 focus:outline-none dark:border-zinc-700 dark:bg-zinc-950 dark:text-zinc-300 dark:file:border-zinc-700 dark:file:bg-zinc-800 dark:file:text-zinc-200 dark:hover:file:bg-zinc-700"
            />
          </label>
          <label className="flex flex-col gap-1.5 text-xs font-medium text-slate-700 dark:text-zinc-300">
            <span>Custom Title (optional)</span>
            <input
              type="text"
              value={title}
              onChange={(e) => setTitle(e.target.value)}
              placeholder="e.g. Architecture Runbook"
              className="rounded-lg border border-slate-200 bg-white px-3 py-1.5 text-xs text-slate-900 placeholder:text-slate-400 focus:border-blue-600 focus:ring-2 focus:ring-blue-600/15 focus:outline-none dark:border-zinc-700 dark:bg-zinc-950 dark:text-zinc-100 dark:placeholder:text-zinc-500"
            />
          </label>
          <button
            type="submit"
            disabled={isSubmitting}
            className="rounded-lg bg-slate-900 px-3 py-2 text-xs font-semibold text-white transition hover:bg-slate-800 disabled:cursor-not-allowed disabled:opacity-50 dark:bg-zinc-100 dark:text-zinc-900 dark:hover:bg-zinc-200"
          >
            {isSubmitting ? "Indexing..." : "Upload & Index"}
          </button>
        </form>
      ) : (
        <form onSubmit={handleTextSubmit} className="flex flex-col gap-3">
          <div className="grid grid-cols-3 gap-2">
            <label className="col-span-2 flex flex-col gap-1.5 text-xs font-medium text-slate-700 dark:text-zinc-300">
              <span>Title</span>
              <input
                type="text"
                value={title}
                onChange={(e) => setTitle(e.target.value)}
                placeholder="e.g. RAG Guidelines"
                className="rounded-lg border border-slate-200 bg-white px-3 py-1.5 text-xs text-slate-900 placeholder:text-slate-400 focus:border-blue-600 focus:ring-2 focus:ring-blue-600/15 focus:outline-none dark:border-zinc-700 dark:bg-zinc-950 dark:text-zinc-100 dark:placeholder:text-zinc-500"
              />
            </label>
            <label className="flex flex-col gap-1.5 text-xs font-medium text-slate-700 dark:text-zinc-300">
              <span>Format</span>
              <select
                value={sourceType}
                onChange={(e) => setSourceType(e.target.value as SourceType)}
                className="rounded-lg border border-slate-200 bg-white px-2 py-1.5 text-xs text-slate-900 focus:border-blue-600 focus:ring-2 focus:ring-blue-600/15 focus:outline-none dark:border-zinc-700 dark:bg-zinc-950 dark:text-zinc-100"
              >
                <option value="markdown">Markdown</option>
                <option value="pdf">PDF Text</option>
              </select>
            </label>
          </div>
          <label className="flex flex-col gap-1.5 text-xs font-medium text-slate-700 dark:text-zinc-300">
            <span>Content</span>
            <textarea
              rows={4}
              value={content}
              onChange={(e) => setContent(e.target.value)}
              placeholder="Paste markdown or documentation text..."
              className="rounded-lg border border-slate-200 bg-white px-3 py-2 text-xs text-slate-900 placeholder:text-slate-400 focus:border-blue-600 focus:ring-2 focus:ring-blue-600/15 focus:outline-none dark:border-zinc-700 dark:bg-zinc-950 dark:text-zinc-100 dark:placeholder:text-zinc-500"
            />
          </label>
          <button
            type="submit"
            disabled={isSubmitting}
            className="rounded-lg bg-slate-900 px-3 py-2 text-xs font-semibold text-white transition hover:bg-slate-800 disabled:cursor-not-allowed disabled:opacity-50 dark:bg-zinc-100 dark:text-zinc-900 dark:hover:bg-zinc-200"
          >
            {isSubmitting ? "Indexing..." : "Index Text"}
          </button>
        </form>
      )}

      {error && (
        <div
          role="alert"
          className="rounded-lg border border-red-200 bg-red-50 px-3 py-2 text-xs text-red-700 dark:border-red-900 dark:bg-red-950/60 dark:text-red-300"
        >
          {error}
        </div>
      )}

      {successMessage && (
        <div
          role="status"
          className="rounded-lg border border-teal-200 bg-teal-50 px-3 py-2 text-xs text-teal-800 dark:border-teal-900 dark:bg-teal-950/60 dark:text-teal-300"
        >
          {successMessage}
        </div>
      )}

      <div className="border-t border-slate-200 pt-3 dark:border-zinc-800">
        <div className="mb-2 flex items-center justify-between text-xs text-slate-500 dark:text-zinc-400">
          <span className="font-medium">Indexed in session</span>
          <span className="rounded bg-slate-100 px-1.5 py-0.5 font-mono text-[11px] text-slate-700 dark:bg-zinc-800 dark:text-zinc-300">
            {ingestedDocs.length}
          </span>
        </div>
        {ingestedDocs.length === 0 ? (
          <p className="text-xs text-slate-400 dark:text-zinc-500">
            No documents indexed yet.
          </p>
        ) : (
          <ul className="flex max-h-48 flex-col gap-1.5 overflow-y-auto pr-1">
            {ingestedDocs.map((doc) => (
              <li
                key={doc.document_id}
                className="flex items-center justify-between rounded-lg border border-slate-200 bg-slate-50 px-2.5 py-1.5 text-xs dark:border-zinc-800 dark:bg-zinc-950"
              >
                <span className="truncate font-medium text-slate-800 dark:text-zinc-200">
                  {doc.title}
                </span>
                <span className="ml-2 shrink-0 rounded border border-slate-200 bg-white px-1.5 py-0.5 font-mono text-[10px] text-slate-600 dark:border-zinc-700 dark:bg-zinc-800 dark:text-zinc-300">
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
