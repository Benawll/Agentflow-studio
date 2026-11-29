import { render, screen } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import { ChatPanel } from "./ChatPanel";

describe("ChatPanel", () => {
  it("renders assistant markdown without raw ** markers", () => {
    render(
      <ChatPanel
        messages={[
          {
            id: "1",
            role: "user",
            content: "Summarize **raw** text",
          },
          {
            id: "2",
            role: "assistant",
            content:
              "## Summary\n\nAgentFlow uses **Hybrid RAG** with `pgvector`.\n\n- Fast retrieval\n- *Grounded* citations",
          },
        ]}
        isStreaming={false}
        selectedCitation={null}
        onSendQuery={vi.fn()}
        onSelectCitation={vi.fn()}
      />
    );

    const strong = screen.getByText("Hybrid RAG");
    expect(strong.tagName).toBe("STRONG");

    const code = screen.getByText("pgvector");
    expect(code.tagName).toBe("CODE");

    const italic = screen.getByText("Grounded");
    expect(italic.tagName).toBe("EM");

    expect(screen.getByRole("heading", { name: "Summary" })).toBeInTheDocument();
    expect(screen.queryByText(/\*\*Hybrid RAG\*\*/)).not.toBeInTheDocument();
    // User message remains plain text
    expect(screen.getByText("Summarize **raw** text")).toBeInTheDocument();
  });
});
