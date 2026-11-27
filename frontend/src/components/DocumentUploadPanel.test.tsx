import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import * as client from "../api/client";
import { DocumentUploadPanel } from "./DocumentUploadPanel";

describe("DocumentUploadPanel", () => {
  afterEach(() => {
    vi.restoreAllMocks();
  });

  it("validates empty file submission and uploads a selected file", async () => {
    const onIngested = vi.fn();
    vi.spyOn(client, "ingestFile").mockResolvedValueOnce({
      document_id: "doc-123",
      title: "notes.md",
      source_type: "markdown",
      chunk_count: 4,
    });

    render(<DocumentUploadPanel ingestedDocs={[]} onIngested={onIngested} />);

    fireEvent.click(screen.getByRole("button", { name: /Upload & Index/i }));
    expect(screen.getByRole("alert")).toHaveTextContent(
      /Please select a Markdown or PDF file/i
    );

    const fileInput = screen.getByLabelText(/Document File/i);
    const file = new File(["# Notes\nContent"], "notes.md", {
      type: "text/markdown",
    });
    fireEvent.change(fileInput, { target: { files: [file] } });
    fireEvent.click(screen.getByRole("button", { name: /Upload & Index/i }));

    await waitFor(() => {
      expect(onIngested).toHaveBeenCalledWith(
        expect.objectContaining({ document_id: "doc-123", chunk_count: 4 })
      );
    });
    expect(screen.getByRole("status")).toHaveTextContent(/Indexed "notes.md"/i);
  });

  it("switches to Paste mode and ingests raw markdown", async () => {
    const onIngested = vi.fn();
    vi.spyOn(client, "ingestText").mockResolvedValueOnce({
      document_id: "doc-456",
      title: "Runbook",
      source_type: "markdown",
      chunk_count: 2,
    });

    render(<DocumentUploadPanel ingestedDocs={[]} onIngested={onIngested} />);

    fireEvent.click(screen.getByRole("button", { name: /^Paste$/i }));
    fireEvent.change(screen.getByLabelText(/^Title$/i), {
      target: { value: "Runbook" },
    });
    fireEvent.change(screen.getByLabelText(/^Content$/i), {
      target: { value: "## Deployment\nUse docker compose." },
    });
    fireEvent.click(screen.getByRole("button", { name: /Index Text/i }));

    await waitFor(() => {
      expect(onIngested).toHaveBeenCalledWith(
        expect.objectContaining({ document_id: "doc-456", title: "Runbook" })
      );
    });
  });
});
