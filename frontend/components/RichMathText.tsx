"use client";

import { memo, useMemo } from "react";
import { MathBlock } from "./MathBlock";

interface Segment {
  kind: "text" | "inline" | "display";
  value: string;
}

const MATH_TOKEN_RE = /(\$\$[\s\S]+?\$\$|\\\[[\s\S]+?\\\]|\\\([\s\S]+?\\\)|\$(?:\\.|[^$\n\\])+\$)/g;
const PURE_LATEX_CMD_RE = /\\(?:frac|dfrac|tfrac|sqrt|lim|int|iint|sum|prod|vec|overline|underline|cdot|times|div|pm|mp|leq|geq|neq|approx|equiv|propto|rightarrow|Rightarrow|Leftarrow|leftrightarrow|implies|iff|alpha|beta|gamma|delta|theta|lambda|mu|pi|sigma|omega|Delta|Sigma|Omega|sin|cos|tan|cot|sec|csc|log|ln|exp|begin|end|quad|qquad|in|notin|subset|cup|cap|infty|left|right|angle|triangle|perp|parallel|circ|degree)\b/;
const ANY_LATEX_CMD_RE = /\\[a-zA-Z]+/;
const MATH_OP_RE = /^[=<>≤≥≠≈+\-*/±∓→⇒]+$/;
const MATH_ATOM_RE = /^[()[\]0-9a-zA-Z.,+\-*/^_=<>{}:]+$/;
const TRAILING_PUNCT_RE = /([.,:;?!]+)$/;

function isTurkishWord(tok: string): boolean {
  const clean = tok.replace(/^[([{"'“‘]+|[.,:;?!)\]}"'”’]+$/g, "");
  if (!clean) return false;
  if (/[çğıİöşüÇĞÖŞÜ]/.test(clean)) return true;
  if (/^(?:ve|veya|ile|ise|icin|olan|olarak|buradan|olur|bulunur|bulabiliriz|elde|edilir|denklem|aralik|ust|alt|toplam|alan|siralama|sekil|seklinde|oldugundan|degerler|birbirine|esitleriz|hesaplariz|kalan|egrinin|altinda|noktasi|noktasidir|olmak|uzere|buna|gore|verilen|istenen|yani|dolayisiyla|ancak|eger|hem|bu|bir|de|da|ki|mi|mu|the|and|for|from|with|then|thus|since|where|when|equals|gives|find|so|is|are|be|of|to|in|at|on|by)$/i.test(clean)) {
    return true;
  }
  // Plain lowercase or capitalized prose words (3+ ASCII letters, excluding known math funcs/diffs)
  if (/^[A-Za-z]{3,}$/.test(clean) && !/^(?:sin|cos|tan|cot|sec|csc|log|lim|exp|min|max|mod|abs|det|lcm|gcd)$/i.test(clean)) {
    return true;
  }
  return false;
}

/**
 * Splits prose into whitespace-delimited tokens without breaking {...} groups or \left...\right blocks.
 */
function tokenizeKeepBraces(input: string): string[] {
  const tokens: string[] = [];
  let i = 0;
  const n = input.length;
  while (i < n) {
    while (i < n && /\s/.test(input[i]!)) i++;
    if (i >= n) break;
    const start = i;
    let braceDepth = 0;
    let leftRightDepth = 0;
    while (i < n) {
      const ch = input[i]!;
      if (ch === "{") {
        braceDepth++;
        i++;
        continue;
      }
      if (ch === "}") {
        braceDepth = Math.max(0, braceDepth - 1);
        i++;
        continue;
      }
      if (ch === "\\" && input.startsWith("\\left", i) && /[^a-zA-Z]/.test(input[i + 5] || " ")) {
        leftRightDepth++;
        i += 5;
        continue;
      }
      if (ch === "\\" && input.startsWith("\\right", i) && /[^a-zA-Z]/.test(input[i + 6] || " ")) {
        leftRightDepth = Math.max(0, leftRightDepth - 1);
        i += 6;
        continue;
      }
      if (/\s/.test(ch) && braceDepth === 0 && leftRightDepth === 0) {
        break;
      }
      i++;
    }
    tokens.push(input.slice(start, i));
  }
  return tokens;
}

/**
 * Extracts bare LaTeX equations embedded inside Turkish/English prose sentences
 * (when the LLM forgot to wrap inline formulas in $...$ delimiters).
 */
function splitBareLatexInProse(text: string): Segment[] {
  const tokens = tokenizeKeepBraces(text);
  if (tokens.length === 0) return [];

  // Pass 1: mark tokens that are unambiguously math (contain LaTeX cmds, ^, _, or pure operators)
  const isStrongMath = tokens.map((tok) => {
    const bare = tok.replace(TRAILING_PUNCT_RE, "");
    if (!bare) return false;
    if (ANY_LATEX_CMD_RE.test(bare)) return true;
    if (/[\\^_{}]/.test(bare) && !isTurkishWord(bare)) return true;
    if (MATH_OP_RE.test(bare)) return true;
    return false;
  });

  // Pass 2: expand math spans outward to capture adjacent variables, numbers, parens, and differentials (e.g. "y = x\sqrt{x}", "dx", "32")
  const isMath = [...isStrongMath];
  const canJoinMath = (tok: string): boolean => {
    const bare = tok.replace(TRAILING_PUNCT_RE, "");
    if (!bare) return false;
    if (isTurkishWord(bare)) return false;
    if (/^[dD][xyztruvs]$/.test(bare)) return true;
    return MATH_ATOM_RE.test(bare) && bare.length <= 24;
  };

  let changed = true;
  while (changed) {
    changed = false;
    for (let i = 0; i < tokens.length; i++) {
      if (isMath[i]) continue;
      if (!canJoinMath(tokens[i]!)) continue;
      const prevTok = i > 0 ? tokens[i - 1]! : "";
      const nextTok = i + 1 < tokens.length ? tokens[i + 1]! : "";
      const prevMath = i > 0 && isMath[i - 1] && !/[.:;?!]$/.test(prevTok);
      const nextMath = i + 1 < tokens.length && isMath[i + 1] && !/[.:;?!]$/.test(tokens[i]!);
      if (prevMath || nextMath) {
        // Avoid swallowing a standalone ending prose number after a sentence boundary unless connected by op/strong math
        const isNumOrVar = /^[\d.,]+$|^[a-zA-Z]$/.test(tokens[i]!.replace(TRAILING_PUNCT_RE, ""));
        if (prevMath && isStrongMath[i - 1]) {
          isMath[i] = true;
          changed = true;
        } else if (nextMath && isStrongMath[i + 1]) {
          isMath[i] = true;
          changed = true;
        } else if (prevMath && MATH_OP_RE.test(prevTok)) {
          isMath[i] = true;
          changed = true;
        } else if (nextMath && MATH_OP_RE.test(nextTok)) {
          isMath[i] = true;
          changed = true;
        } else if (isNumOrVar && (prevMath && nextMath)) {
          isMath[i] = true;
          changed = true;
        }
      }
    }
  }

  // Pass 3: emit alternating text / inline math segments with clean spacing and trailing punctuation kept as text
  const rawSegs: Segment[] = [];
  let i = 0;
  while (i < tokens.length) {
    if (!isMath[i]) {
      const start = i;
      while (i < tokens.length && !isMath[i]) i++;
      rawSegs.push({ kind: "text", value: tokens.slice(start, i).join(" ") });
      continue;
    }
    const mathParts: string[] = [];
    let tailPunct = "";
    while (i < tokens.length && isMath[i]) {
      let tok = tokens[i]!;
      const isLastInRun = i + 1 >= tokens.length || !isMath[i + 1];
      if (isLastInRun) {
        const pm = tok.match(TRAILING_PUNCT_RE);
        if (pm && !tok.endsWith("\\.")) {
          tailPunct = pm[1]!;
          tok = tok.slice(0, -tailPunct.length);
        }
      }
      if (tok) mathParts.push(tok);
      i++;
      if (tailPunct) break;
    }
    if (mathParts.length > 0) {
      rawSegs.push({ kind: "inline", value: mathParts.join(" ") });
    }
    if (tailPunct) {
      rawSegs.push({ kind: "text", value: tailPunct });
    }
  }

  // Restore single space separators between adjacent segments (except directly before punctuation)
  const out: Segment[] = [];
  for (let sIdx = 0; sIdx < rawSegs.length; sIdx++) {
    const cur = rawSegs[sIdx]!;
    if (sIdx > 0) {
      const prev = rawSegs[sIdx - 1]!;
      const startsWithPunct = cur.kind === "text" && /^[.,:;?!)]/.test(cur.value);
      if (!startsWithPunct && !(prev.kind === "text" && prev.value.endsWith(" ")) && !(cur.kind === "text" && cur.value.startsWith(" "))) {
        const last = out[out.length - 1];
        if (last && last.kind === "text") {
          last.value += " ";
        } else {
          out.push({ kind: "text", value: " " });
        }
      }
    }
    const last = out[out.length - 1];
    if (last && last.kind === "text" && cur.kind === "text") {
      last.value += cur.value;
    } else {
      out.push({ ...cur });
    }
  }
  return out;
}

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

  // Turkish/English prose that contains bare LaTeX commands without $ delimiters
  if (PURE_LATEX_CMD_RE.test(text)) {
    return splitBareLatexInProse(text);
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
