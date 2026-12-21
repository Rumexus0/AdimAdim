"use client";

import { useState } from "react";
import { useTranslations } from "next-intl";
import { confidenceLevel } from "@/lib/format";
import type { ExtractedQuestion, ExtractionResult, Mode } from "@/lib/schemas";
import { MathBlock } from "./MathBlock";
import { VisualDataPanel } from "./VisualDataPanel";

interface ExtractionReviewProps {
  extraction: ExtractionResult;
  question: ExtractedQuestion;
  mode: Mode;
  onModeChange: (m: Mode) => void;
  variableSolve: boolean;
  onVariableSolveChange: (v: boolean) => void;
  saveHistory: boolean;
  onSaveHistoryChange: (v: boolean) => void;
  canSaveHistory: boolean;
  onQuestionChange: (q: ExtractedQuestion) => void;
  onSolve: (summaryConfirmed: boolean) => void;
  onBack: () => void;
}

export function ExtractionReview({
  extraction,
  question,
  mode,
  onModeChange,
  variableSolve,
  onVariableSolveChange,
  saveHistory,
  onSaveHistoryChange,
  canSaveHistory,
  onQuestionChange,
  onSolve,
  onBack,
}: ExtractionReviewProps) {
  const t = useTranslations("review");
  const tm = useTranslations("modes");
  const [editing, setEditing] = useState(question.confidence < 0.8);
  const [summaryConfirmed, setSummaryConfirmed] = useState(false);

  const isUnknownVisual = question.visual_data?.visual_type === "unknown";
  const hasUnreadable = (question.visual_data?.unreadable?.length ?? 0) > 0;
  const lvl = confidenceLevel(question.confidence);
  const blocked = isUnknownVisual && !summaryConfirmed;

  return (
    <div className="space-y-4">
      <div className="card p-4 sm:p-6 space-y-4">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <h2 className="text-lg font-bold">{t("title")}</h2>
          <div className="flex items-center gap-2 text-xs">
            <span className="rounded-full px-2.5 py-0.5 font-semibold" style={{ backgroundColor: "var(--accent-soft)", color: "var(--accent)" }}>
              {question.subject} · {question.difficulty}
            </span>
            <span
              className="rounded-full px-2.5 py-0.5 font-semibold"
              style={{
                backgroundColor: lvl === "high" ? "var(--ok-soft)" : lvl === "medium" ? "var(--warn-soft)" : "var(--bad-soft)",
                color: lvl === "high" ? "var(--ok)" : lvl === "medium" ? "var(--warn)" : "var(--bad)",
              }}
            >
              {t("confidence")}: %{Math.round(question.confidence * 100)}
            </span>
          </div>
        </div>

        {extraction.notices.map((n, i) => (
          <div key={i} className="rounded-lg p-3 text-xs font-medium" style={{ backgroundColor: "var(--warn-soft)", color: "var(--warn)" }}>
            {n}
          </div>
        ))}

        {extraction.retake_suggested && (
          <div className="rounded-lg p-3 text-sm font-medium" style={{ backgroundColor: "var(--bad-soft)", color: "var(--bad)" }}>
            {t("retakeWarn")}
          </div>
        )}

        {question.confidence < 0.8 && (
          <div className="rounded-lg p-3 text-sm font-medium" style={{ backgroundColor: "var(--warn-soft)", color: "var(--warn)" }}>
            {t("lowConfWarn")}
          </div>
        )}

        <div className="space-y-2">
          <div className="flex items-center justify-between">
            <span className="text-xs font-semibold" style={{ color: "var(--text-muted)" }}>
              {t("previewLabel")}
            </span>
            <button type="button" className="text-xs underline" style={{ color: "var(--accent)" }} onClick={() => setEditing((v) => !v)}>
              {editing ? "Düzenlemeyi gizle" : "LaTeX Düzenle"}
            </button>
          </div>
          <div className="rounded-lg p-4 overflow-x-auto" style={{ backgroundColor: "var(--surface-muted)" }}>
            <MathBlock latex={question.latex} />
          </div>
          {editing && (
            <div className="space-y-1">
              <label htmlFor="latex-editor" className="text-xs font-semibold block">
                {t("latexLabel")}
              </label>
              <textarea
                id="latex-editor"
                data-testid="latex-editor"
                rows={3}
                value={question.latex}
                onChange={(e) => onQuestionChange({ ...question, latex: e.target.value, plain_text: e.target.value })}
                className="w-full rounded-lg border p-2.5 text-sm font-mono bg-transparent"
                style={{ borderColor: "var(--border)" }}
              />
            </div>
          )}
        </div>

        {isUnknownVisual && question.visual_data && (
          <div className="rounded-lg border p-4 space-y-2" style={{ borderColor: "var(--warn)", backgroundColor: "var(--warn-soft)" }}>
            <h3 className="text-sm font-bold">{t("seenSummaryTitle")}</h3>
            <p className="text-sm">{question.visual_data.seen_summary}</p>
            <label className="flex items-center gap-2 text-sm font-medium cursor-pointer pt-1">
              <input
                type="checkbox"
                checked={summaryConfirmed}
                onChange={(e) => setSummaryConfirmed(e.target.checked)}
                data-testid="confirm-seen-summary"
              />
              <span>{t("seenSummaryCheck")}</span>
            </label>
          </div>
        )}

        {hasUnreadable && (
          <label className="flex items-center gap-2 text-sm cursor-pointer">
            <input type="checkbox" checked={variableSolve} onChange={(e) => onVariableSolveChange(e.target.checked)} />
            <span>{t("variableSolve")}</span>
          </label>
        )}

        <div className="flex flex-wrap items-center justify-between gap-4 pt-2 border-t" style={{ borderColor: "var(--border)" }}>
          <div className="flex flex-wrap items-center gap-2" role="radiogroup" aria-label={tm("label")}>
            {(["short", "detailed", "tutor"] as const).map((m) => (
              <button
                key={m}
                type="button"
                role="radio"
                aria-checked={mode === m}
                data-testid={`mode-${m}`}
                onClick={() => onModeChange(m)}
                className="rounded-lg px-3 py-1.5 text-sm border font-medium"
                style={{
                  borderColor: mode === m ? "var(--accent)" : "var(--border)",
                  backgroundColor: mode === m ? "var(--accent-soft)" : "transparent",
                  color: mode === m ? "var(--accent)" : "var(--text)",
                }}
              >
                {tm(m)}
              </button>
            ))}
          </div>

          {canSaveHistory && (
            <label className="flex items-center gap-2 text-xs cursor-pointer">
              <input type="checkbox" checked={saveHistory} onChange={(e) => onSaveHistoryChange(e.target.checked)} />
              <span>{t("saveHistory")}</span>
            </label>
          )}
        </div>

        <div className="flex flex-wrap justify-between gap-3 pt-2">
          <button type="button" className="btn-secondary text-sm" onClick={onBack}>
            {t("backCrop")}
          </button>
          <button
            type="button"
            className="btn-primary"
            data-testid="solve-btn"
            disabled={blocked}
            onClick={() => onSolve(summaryConfirmed)}
          >
            {t("solveBtn")}
          </button>
        </div>
      </div>

      {question.visual_data && (
        <VisualDataPanel
          visualData={question.visual_data}
          onChange={(vd) => onQuestionChange({ ...question, visual_data: vd })}
        />
      )}
    </div>
  );
}
