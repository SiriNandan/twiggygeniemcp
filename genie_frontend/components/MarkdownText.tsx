"use client";

import React from "react";

/**
 * Safe, zero-dependency Markdown renderer producing pure React nodes (no innerHTML).
 * Supports headings, bullet/numbered lists, fenced code blocks, blockquotes, tables,
 * bold, italic, inline code, and http/https links.
 */
function renderInline(text: string, keyPrefix: string): React.ReactNode[] {
  const nodes: React.ReactNode[] = [];
  const tokenRegex =
    /(`[^`]+`|\*\*[^*]+\*\*|__[^_]+__|\[[^\]]+\]\(https?:\/\/[^\s)]+\)|\*[^*\n]+\*|_[^_\n]+_)/g;

  let lastIdx = 0;
  let match: RegExpExecArray | null;
  let partIdx = 0;

  while ((match = tokenRegex.exec(text)) !== null) {
    if (match.index > lastIdx) {
      nodes.push(text.slice(lastIdx, match.index));
    }
    const tok = match[0];
    const key = `${keyPrefix}-${partIdx++}`;

    if (tok.startsWith("`") && tok.endsWith("`")) {
      nodes.push(
        <code
          key={key}
          className="rounded bg-semolina px-1.5 py-0.5 font-mono text-[0.85em] font-semibold text-chilli"
        >
          {tok.slice(1, -1)}
        </code>
      );
    } else if (
      (tok.startsWith("**") && tok.endsWith("**")) ||
      (tok.startsWith("__") && tok.endsWith("__"))
    ) {
      nodes.push(
        <strong key={key} className="font-bold text-ink">
          {renderInline(tok.slice(2, -2), key)}
        </strong>
      );
    } else if (tok.startsWith("[")) {
      const linkMatch = tok.match(/^\[([^\]]+)\]\((https?:\/\/[^\s)]+)\)$/);
      if (linkMatch) {
        nodes.push(
          <a
            key={key}
            href={linkMatch[2]}
            target="_blank"
            rel="noopener noreferrer"
            className="font-semibold text-chilli underline underline-offset-2 hover:opacity-85"
          >
            {linkMatch[1]}
          </a>
        );
      } else {
        nodes.push(tok);
      }
    } else if (
      (tok.startsWith("*") && tok.endsWith("*")) ||
      (tok.startsWith("_") && tok.endsWith("_"))
    ) {
      nodes.push(
        <em key={key} className="italic">
          {renderInline(tok.slice(1, -1), key)}
        </em>
      );
    } else {
      nodes.push(tok);
    }

    lastIdx = match.index + tok.length;
  }

  if (lastIdx < text.length) {
    nodes.push(text.slice(lastIdx));
  }
  return nodes;
}

export default function MarkdownText({ content }: { content: string }) {
  if (!content) return null;

  const lines = content.replace(/\r\n/g, "\n").split("\n");
  const blocks: React.ReactNode[] = [];
  let i = 0;
  let blockKey = 0;

  while (i < lines.length) {
    const line = lines[i];

    // Skip blank lines
    if (!line.trim()) {
      i++;
      continue;
    }

    // Fenced code block
    if (line.trim().startsWith("```")) {
      const codeLines: string[] = [];
      i++;
      while (i < lines.length && !lines[i].trim().startsWith("```")) {
        codeLines.push(lines[i]);
        i++;
      }
      if (i < lines.length) i++;
      blocks.push(
        <pre
          key={`b-${blockKey++}`}
          className="my-2 overflow-x-auto rounded-xl border border-ink/15 bg-semolina/80 p-3 font-mono text-xs text-ink"
        >
          <code>{codeLines.join("\n")}</code>
        </pre>
      );
      continue;
    }

    // Headings
    const headingMatch = line.match(/^(#{1,4})\s+(.+)$/);
    if (headingMatch) {
      const level = headingMatch[1].length;
      const text = headingMatch[2];
      const cls =
        level === 1
          ? "font-display text-lg font-extrabold text-ink mt-2 mb-1"
          : level === 2
          ? "font-display text-base font-bold text-ink mt-2 mb-1"
          : "font-display text-sm font-bold text-ink mt-1.5 mb-0.5";
      blocks.push(
        <div key={`b-${blockKey++}`} className={cls}>
          {renderInline(text, `h-${blockKey}`)}
        </div>
      );
      i++;
      continue;
    }

    // Markdown Table
    if (
      line.includes("|") &&
      i + 1 < lines.length &&
      /^\s*\|?[\s:-]+\|[\s|:-]*$/.test(lines[i + 1])
    ) {
      const parseRow = (r: string) =>
        r
          .trim()
          .replace(/^\|/, "")
          .replace(/\|$/, "")
          .split("|")
          .map((c) => c.trim());
      const headers = parseRow(line);
      i += 2;
      const rows: string[][] = [];
      while (i < lines.length && lines[i].includes("|") && lines[i].trim()) {
        rows.push(parseRow(lines[i]));
        i++;
      }
      const k = `tbl-${blockKey++}`;
      blocks.push(
        <div
          key={k}
          className="my-2 overflow-x-auto rounded-xl border border-ink/15"
        >
          <table className="w-full border-collapse text-left text-xs">
            <thead className="bg-semolina/80 font-bold text-ink">
              <tr>
                {headers.map((h, hi) => (
                  <th key={hi} className="border-b border-ink/10 px-3 py-1.5">
                    {renderInline(h, `${k}-th-${hi}`)}
                  </th>
                ))}
              </tr>
            </thead>
            <tbody>
              {rows.map((row, ri) => (
                <tr key={ri} className="even:bg-semolina/30">
                  {row.map((cell, ci) => (
                    <td
                      key={ci}
                      className="border-b border-ink/5 px-3 py-1.5 text-ink/85"
                    >
                      {renderInline(cell, `${k}-td-${ri}-${ci}`)}
                    </td>
                  ))}
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      );
      continue;
    }

    // Blockquote
    if (line.trim().startsWith(">")) {
      const quoteLines: string[] = [];
      while (i < lines.length && lines[i].trim().startsWith(">")) {
        quoteLines.push(lines[i].trim().replace(/^>\s?/, ""));
        i++;
      }
      const k = `q-${blockKey++}`;
      blocks.push(
        <blockquote
          key={k}
          className="my-2 border-l-4 border-turmeric bg-semolina/50 px-3 py-2 text-xs italic text-ink/85"
        >
          {renderInline(quoteLines.join(" "), k)}
        </blockquote>
      );
      continue;
    }

    // Unordered list
    if (/^\s*[-*•]\s+/.test(line)) {
      const items: string[] = [];
      while (i < lines.length && /^\s*[-*•]\s+/.test(lines[i])) {
        items.push(lines[i].replace(/^\s*[-*•]\s+/, ""));
        i++;
      }
      const k = `ul-${blockKey++}`;
      blocks.push(
        <ul key={k} className="my-1.5 list-disc space-y-1 pl-5 text-sm">
          {items.map((it, idx) => (
            <li key={idx}>{renderInline(it, `${k}-${idx}`)}</li>
          ))}
        </ul>
      );
      continue;
    }

    // Ordered list
    if (/^\s*\d+\.\s+/.test(line)) {
      const items: string[] = [];
      while (i < lines.length && /^\s*\d+\.\s+/.test(lines[i])) {
        items.push(lines[i].replace(/^\s*\d+\.\s+/, ""));
        i++;
      }
      const k = `ol-${blockKey++}`;
      blocks.push(
        <ol key={k} className="my-1.5 list-decimal space-y-1 pl-5 text-sm">
          {items.map((it, idx) => (
            <li key={idx}>{renderInline(it, `${k}-${idx}`)}</li>
          ))}
        </ol>
      );
      continue;
    }

    // Regular paragraph (group consecutive plain lines)
    const paraLines: string[] = [];
    while (
      i < lines.length &&
      lines[i].trim() &&
      !lines[i].trim().startsWith("```") &&
      !/^(#{1,4})\s+/.test(lines[i]) &&
      !lines[i].trim().startsWith(">") &&
      !/^\s*[-*•]\s+/.test(lines[i]) &&
      !/^\s*\d+\.\s+/.test(lines[i])
    ) {
      paraLines.push(lines[i]);
      i++;
    }
    const k = `p-${blockKey++}`;
    blocks.push(
      <p key={k} className="leading-relaxed">
        {paraLines.map((pl, idx) => (
          <React.Fragment key={idx}>
            {idx > 0 && <br />}
            {renderInline(pl, `${k}-${idx}`)}
          </React.Fragment>
        ))}
      </p>
    );
  }

  return <div className="space-y-2">{blocks}</div>;
}
