"use client";

import { memo, useMemo } from "react";
import { MathBlock } from "./MathBlock";

interface Segment {
  kind: "text" | "inline" | "display";
  value: string;
}

const MATH_TOKEN_RE = /(\$\$[\s\S]+?\$\$|\\\[[\s\S]+?\\\]|\\\([\s\S]+?\\\)|\$(?:\\.|[^$\n\\])+\$)/g;
const PURE_LATEX_CMD_RE = /\\(?:frac|sqrt|lim|int|sum|prod|vec|overline|underline|cdot|times|div|pm|mp|leq|geq|neq|approx|rightarrow|Rightarrow|Leftarrow|leftrightarrow|alpha|beta|gamma|delta|theta|lambda|mu|pi|sigma|omega|Delta|Sigma|Omega|sin|cos|tan|log|ln|exp|begin|end|quad|qquad|in|notin|subset|cup|cap|infty)\b/;

/**
 * Unwraps `\text{prose}` chunks that LLMs sometimes emit around full Turkish sentences
 * so prose wraps naturally instead of overflowing inside KaTeX math mode.
 */
function unwrapTextBlocks(input: string): string {
  // Convert \text{...} to plain text when it contains prose (spaces, Turkish letters, or Roman/word text)
  return input.replace(/\\text\{([^{}]*)\}/g, (match, inner: string) => {
    if (/[çğıİöşüÇĞİÖŞÜ\s]|[a-zA-Z]{2,}|\b[IVX]+\b/.test(inner)) {
      return inner;
    }
    return match;
  });
}

function hasTurkishProse(text: string): boolean {
  const words = text.trim().split(/\s+/);
  return words.length >= 3 && /[a-zA-ZçğıİöşüÇĞİÖŞÜ]{3,}/.test(text);
}

/**
 * Splits mixed prose + LaTeX into naturally wrapping segments.
 * Prevents KaTeX from stripping spaces and italicizing plain Turkish sentences.
 */
export function parseRichMath(raw: string): Segment[] {
  const text = (raw || "").trim();
  if (!text) return [];

  // Already contains explicit math delimiters: split strictly on them
  if (MATH_TOKEN_RE.test(text)) {
    MATH_TOKEN_RE.lastIndex = 0;
    const segments: Segment[] = [];
    let last = 0;
    let m: RegExpExecArray | null;
    while ((m = MATH_TOKEN_RE.exec(text)) !== null) {
      if (m.index > last) {
        segments.push({ kind: "text", value: text.slice(last, m.index) });
      }
      const tok = m[0];
      if (tok.startsWith("$$") && tok.endsWith("$$")) {
        segments.push({ kind: "display", value: tok.slice(2, -2).trim() });
      } else if (tok.startsWith("\\[") && tok.endsWith("\\]")) {
        segments.push({ kind: "display", value: tok.slice(2, -2).trim() });
      } else if (tok.startsWith("\\(") && tok.endsWith("\\)")) {
        segments.push({ kind: "inline", value: tok.slice(2, -2).trim() });
      } else if (tok.startsWith("$") && tok.endsWith("$")) {
        segments.push({ kind: "inline", value: tok.slice(1, -1).trim() });
      }
      last = m.index + tok.length;
    }
    if (last < text.length) {
      segments.push({ kind: "text", value: text.slice(last) });
    }
    return segments;
  }

  // No $ delimiters: unwrap any \text{...} blocks into readable prose + inline math tokens
  if (/\\text\{/.test(text)) {
    const unwrapped = unwrapTextBlocks(text);
    // Split on sequences that contain math operators/commands so prose wraps cleanly
    const parts = unwrapped.split(/([A-Za-z0-9_^{}]*(?:\\[a-zA-Z]+|[=<>^_])[A-Za-z0-9_^{}\\,\s+\-*/()]*)/g);
    const out: Segment[] = [];
    for (const p of parts) {
      if (!p) continue;
      if (PURE_LATEX_CMD_RE.test(p) || /[_^]\{?[A-Za-z0-9]+\}?/.test(p)) {
        const trimmed = p.trim();
        if (trimmed) {
          if (p.startsWith(" ")) out.push({ kind: "text", value: " " });
          out.push({ kind: "inline", value: trimmed });
          if (p.endsWith(" ")) out.push({ kind: "text", value: " " });
          continue;
        }
      }
      out.push({ kind: "text", value: p });
    }
    // Merge adjacent text segments for clean output
    const merged: Segment[] = [];
    for (const seg of out) {
      const prev = merged[merged.length - 1];
      if (prev && prev.kind === "text" && seg.kind === "text") {
        prev.value += seg.value;
      } else {
        merged.push(seg);
      }
    }
    return merged;
  }

  // Pure formula without Turkish prose sentence -> render inline math
  if (!hasTurkishProse(text) && (PURE_LATEX_CMD_RE.test(text) || /[=<>^_+\-*/]/.test(text))) {
    return [{ kind: "inline", value: text }];
  }

  // Plain prose sentence (like "Basit sarkaçta genlik noktasından...") -> keep as readable text
  return [{ kind: "text", value: text }];
}

interface RichMathTextProps {
  text: string;
  className?: string;
}

export const RichMathText = memo(function RichMathText({ text, className = "" }: RichMathTextProps) {
  const segments = useMemo(() => parseRichMath(text), [text]);
  if (segments.length === 0) return null;

  return (
    <span className={`break-words leading-relaxed ${className}`}>
      {segments.map((seg, i) => {
        if (seg.kind === "text") {
          return <span key={i}>{seg.value}</span>;
        }
        if (seg.kind === "display") {
          return (
            <span key={i} className="block my-2 overflow-x-auto">
              <MathBlock latex={seg.value} display />
            </span>
          );
        }
        return <MathBlock key={i} latex={seg.value} display={false} className="inline-block align-baseline mx-0.5" />;
      })}
    </span>
  );
});
