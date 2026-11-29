import type { ReactNode } from "react";

interface MarkdownContentProps {
  content: string;
}

const INLINE_TOKEN_PATTERN =
  "(`[^`\\n]+`|\\*\\*[^*\\n]+?\\*\\*|__[^_\\n]+?__|\\*[^*\\n]+?\\*|_[^_\\n]+?_|\\[[^\\]\\n]+\\]\\((https?:\\/\\/[^\\s)]+)\\))";

function renderInline(text: string, keyPrefix: string): ReactNode[] {
  const nodes: ReactNode[] = [];
  const regex = new RegExp(INLINE_TOKEN_PATTERN, "g");
  let lastIndex = 0;
  let matchIndex = 0;

  let match: RegExpExecArray | null = regex.exec(text);

  while (match !== null) {
    if (match.index > lastIndex) {
      nodes.push(text.slice(lastIndex, match.index));
    }

    const token = match[0];
    const key = `${keyPrefix}-tok-${matchIndex++}`;

    if (token.startsWith("`") && token.endsWith("`")) {
      nodes.push(
        <code
          key={key}
          className="rounded bg-slate-100 px-1 py-0.5 font-mono text-[12px] text-slate-800 dark:bg-zinc-800 dark:text-zinc-200"
        >
          {token.slice(1, -1)}
        </code>
      );
    } else if (
      (token.startsWith("**") && token.endsWith("**")) ||
      (token.startsWith("__") && token.endsWith("__"))
    ) {
      nodes.push(
        <strong
          key={key}
          className="font-semibold text-slate-900 dark:text-zinc-100"
        >
          {renderInline(token.slice(2, -2), key)}
        </strong>
      );
    } else if (
      (token.startsWith("*") && token.endsWith("*")) ||
      (token.startsWith("_") && token.endsWith("_"))
    ) {
      nodes.push(
        <em key={key} className="italic">
          {renderInline(token.slice(1, -1), key)}
        </em>
      );
    } else if (token.startsWith("[")) {
      const closeBracket = token.indexOf("](");
      const label = token.slice(1, closeBracket);
      const url = match[2];
      nodes.push(
        <a
          key={key}
          href={url}
          target="_blank"
          rel="noreferrer noopener"
          className="text-blue-600 underline hover:text-blue-700 dark:text-blue-400 dark:hover:text-blue-300"
        >
          {label}
        </a>
      );
    }

    lastIndex = match.index + token.length;
    match = regex.exec(text);
  }

  if (lastIndex < text.length) {
    nodes.push(text.slice(lastIndex));
  }

  return nodes;
}

function renderTextBlocks(block: string, blockKey: string): ReactNode[] {
  const lines = block.split("\n");
  const elements: ReactNode[] = [];
  let i = 0;

  while (i < lines.length) {
    const line = lines[i];
    const trimmed = line.trim();

    if (!trimmed) {
      i += 1;
      continue;
    }

    const headingMatch = /^(#{1,3})\s+(.+)$/.exec(trimmed);
    if (headingMatch) {
      const level = headingMatch[1].length;
      const text = headingMatch[2];
      const key = `${blockKey}-h-${i}`;
      if (level === 1) {
        elements.push(
          <h3
            key={key}
            className="mt-2 mb-1 text-[15px] font-semibold text-slate-900 first:mt-0 dark:text-zinc-100"
          >
            {renderInline(text, key)}
          </h3>
        );
      } else if (level === 2) {
        elements.push(
          <h4
            key={key}
            className="mt-2 mb-1 text-[14px] font-semibold text-slate-900 first:mt-0 dark:text-zinc-100"
          >
            {renderInline(text, key)}
          </h4>
        );
      } else {
        elements.push(
          <h5
            key={key}
            className="mt-1.5 mb-0.5 text-[13.5px] font-semibold text-slate-800 first:mt-0 dark:text-zinc-200"
          >
            {renderInline(text, key)}
          </h5>
        );
      }
      i += 1;
      continue;
    }

    if (/^[-*]\s+/.test(trimmed)) {
      const items: string[] = [];
      const start = i;
      while (i < lines.length && /^[-*]\s+/.test(lines[i].trim())) {
        items.push(lines[i].trim().replace(/^[-*]\s+/, ""));
        i += 1;
      }
      const key = `${blockKey}-ul-${start}`;
      elements.push(
        <ul key={key} className="my-1.5 list-disc space-y-1 pl-5">
          {items.map((item, idx) => (
            <li key={`${key}-${idx}`}>{renderInline(item, `${key}-${idx}`)}</li>
          ))}
        </ul>
      );
      continue;
    }

    if (/^\d+\.\s+/.test(trimmed)) {
      const items: string[] = [];
      const start = i;
      while (i < lines.length && /^\d+\.\s+/.test(lines[i].trim())) {
        items.push(lines[i].trim().replace(/^\d+\.\s+/, ""));
        i += 1;
      }
      const key = `${blockKey}-ol-${start}`;
      elements.push(
        <ol key={key} className="my-1.5 list-decimal space-y-1 pl-5">
          {items.map((item, idx) => (
            <li key={`${key}-${idx}`}>{renderInline(item, `${key}-${idx}`)}</li>
          ))}
        </ol>
      );
      continue;
    }

    if (trimmed.startsWith("> ")) {
      const quoteLines: string[] = [];
      const start = i;
      while (i < lines.length && lines[i].trim().startsWith("> ")) {
        quoteLines.push(lines[i].trim().slice(2));
        i += 1;
      }
      const key = `${blockKey}-bq-${start}`;
      elements.push(
        <blockquote
          key={key}
          className="my-1.5 border-l-2 border-slate-300 pl-3 text-slate-600 italic dark:border-zinc-600 dark:text-zinc-400"
        >
          {renderInline(quoteLines.join(" "), key)}
        </blockquote>
      );
      continue;
    }

    const paraLines: string[] = [];
    const start = i;
    while (
      i < lines.length &&
      lines[i].trim() !== "" &&
      !/^(#{1,3})\s+/.test(lines[i].trim()) &&
      !/^[-*]\s+/.test(lines[i].trim()) &&
      !/^\d+\.\s+/.test(lines[i].trim()) &&
      !lines[i].trim().startsWith("> ")
    ) {
      paraLines.push(lines[i]);
      i += 1;
    }
    const key = `${blockKey}-p-${start}`;
    elements.push(
      <p key={key} className="my-1.5 first:mt-0 last:mb-0">
        {paraLines.map((pLine, idx) => (
          <span key={`${key}-l-${idx}`}>
            {idx > 0 && <br />}
            {renderInline(pLine, `${key}-l-${idx}`)}
          </span>
        ))}
      </p>
    );
  }

  return elements;
}

export function MarkdownContent({ content }: MarkdownContentProps) {
  const segments = content.split(/(```[\s\S]*?```)/g);

  return (
    <div className="text-[13.5px] leading-relaxed text-slate-800 dark:text-zinc-200">
      {segments.map((segment, index) => {
        if (!segment) {
          return null;
        }
        if (segment.startsWith("```") && segment.endsWith("```")) {
          const inner = segment.slice(3, -3).replace(/^\w*\r?\n/, "");
          return (
            <pre
              key={`code-${index}`}
              className="my-2 overflow-x-auto rounded-lg border border-slate-200 bg-slate-900 p-3 font-mono text-xs text-slate-100 dark:border-zinc-700 dark:bg-zinc-950"
            >
              <code>{inner}</code>
            </pre>
          );
        }
        return (
          <div key={`txt-${index}`}>
            {renderTextBlocks(segment, `blk-${index}`)}
          </div>
        );
      })}
    </div>
  );
}
