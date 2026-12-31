"use client";

import { memo, useMemo } from "react";
import katex from "katex";

interface MathBlockProps {
  latex: string;
  display?: boolean;
  className?: string;
}

/** Accessible KaTeX renderer with screen-reader plain-text label. */
export const MathBlock = memo(function MathBlock({ latex, display = true, className = "" }: MathBlockProps) {
  const html = useMemo(() => {
    try {
      return katex.renderToString(latex || "", {
        displayMode: display,
        output: "htmlAndMathml",
        throwOnError: false,
        strict: "ignore",
      });
    } catch {
      return "";
    }
  }, [latex, display]);

  if (!latex) return null;
  if (!html) {
    return <span className={`font-mono text-sm ${className}`}>{latex}</span>;
  }
  return (
    <span
      role="math"
      aria-label={latex}
      className={className}
      dangerouslySetInnerHTML={{ __html: html }}
    />
  );
});
