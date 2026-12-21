"use client";

import { useState } from "react";
import { useLocale, useTranslations } from "next-intl";
import {
  AlertTriangle,
  ArrowLeft,
  ArrowRight,
  BookOpen,
  ImageIcon,
  ListChecks,
  Pencil,
  ShieldAlert,
  Sparkles,
  Zap,
} from "lucide-react";
import { confidenceLevel } from "@/lib/format";
import { difficultyLabel, subjectLabel, type Locale } from "@/lib/labels";
import type { ExtractedQuestion, ExtractionResult, Mode } from "@/lib/schemas";
import { RichMathText } from "./RichMathText";
import { VisualDataPanel } from "./VisualDataPanel";

interface ExtractionReviewProps {
  extraction: ExtractionResult;
  question: ExtractedQuestion;
  previewUrl?: string | null;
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

const MODE_META = [
  { id: "short" as const, Icon: Zap, descKey: "modeHintShort" as const },
  { id: "detailed" as const, Icon: ListChecks, descKey: "modeHintDetailed" as const },
  { id: "tutor" as const, Icon: BookOpen, descKey: "modeHintTutor" as const },
];

export function ExtractionReview({
  extraction,
  question,
  previewUrl,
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
  const locale = (useLocale() === "en" ? "en" : "tr") as Locale;
  const [editing, setEditing] = useState(question.confidence < 0.8);
  const [summaryConfirmed, setSummaryConfirmed] = useState(false);

  const isUnknownVisual = question.visual_data?.visual_type === "unknown";
  const hasUnreadable = (question.visual_data?.unreadable?.length ?? 0) > 0;
  const lvl = confidenceLevel(question.confidence);
  const blocked = isUnknownVisual && !summaryConfirmed;

  const confBg = lvl === "high" ? "var(--ok-soft)" : lvl === "medium" ? "var(--warn-soft)" : "var(--bad-soft)";
  const confFg = lvl === "high" ? "var(--ok)" : lvl === "medium" ? "var(--warn)" : "var(--bad)";

  return (
    <div className="space-y-5 enter-rise">
      <div className="card p-5 sm:p-6 space-y-5">
        <div className="flex flex-wrap items-start justify-between gap-3">
          <div className="space-y-1">
            <h2 className="font-display text-2xl sm:text-[1.7rem] font-medium tracking-tight leading-tight">
              {t("title")}
            </h2>
            {question.topic && (
              <p className="text-xs" style={{ color: "var(--text-muted)" }}>
                {question.topic}
              </p>
            )}
          </div>
          <div className="flex flex-wrap items-center gap-2 text-xs">
            <span
              className="inline-flex items-center rounded-md px-2.5 py-1 font-medium border"
              style={{
                backgroundColor: "var(--surface-muted)",
                borderColor: "var(--border)",
                color: "var(--text-secondary)",
              }}
            >
              {subjectLabel(question.subject, locale)} · {difficultyLabel(question.difficulty, locale)}
            </span>
            <span
              className="font-mono-num inline-flex items-center rounded-md px-2.5 py-1 font-medium"
              style={{ backgroundColor: confBg, color: confFg }}
            >
              {t("confidence")} %{Math.round(question.confidence * 100)}
            </span>
          </div>
        </div>

        {(extraction.notices.length > 0 || extraction.retake_suggested || question.confidence < 0.8) && (
          <div className="space-y-2">
            {extraction.notices.map((n, i) => (
              <div
                key={i}
                className="flex items-start gap-2.5 rounded-lg p-3 text-xs border"
                style={{
                  backgroundColor: "var(--warn-soft)",
                  color: "var(--warn)",
                  borderColor: "color-mix(in srgb, var(--warn) 25%, transparent)",
                }}
              >
                <ShieldAlert className="h-4 w-4 shrink-0 mt-0.5" strokeWidth={1.6} />
                <span>{n}</span>
              </div>
            ))}
            {extraction.retake_suggested && (
              <div
                className="flex items-start gap-2.5 rounded-lg p-3 text-sm border"
                style={{
                  backgroundColor: "var(--bad-soft)",
                  color: "var(--bad)",
                  borderColor: "color-mix(in srgb, var(--bad) 25%, transparent)",
                }}
              >
                <AlertTriangle className="h-4 w-4 shrink-0 mt-0.5" strokeWidth={1.6} />
                <span>{t("retakeWarn")}</span>
              </div>
            )}
            {question.confidence < 0.8 && (
              <div
                className="flex items-start gap-2.5 rounded-lg p-3 text-sm border"
                style={{
                  backgroundColor: "var(--warn-soft)",
                  color: "var(--warn)",
                  borderColor: "color-mix(in srgb, var(--warn) 25%, transparent)",
                }}
              >
                <AlertTriangle className="h-4 w-4 shrink-0 mt-0.5" strokeWidth={1.6} />
                <span>{t("lowConfWarn")}</span>
              </div>
            )}
          </div>
        )}

        <div className={previewUrl ? "grid grid-cols-1 lg:grid-cols-12 gap-5 items-start" : "space-y-4"}>
          {previewUrl && (
            <div className="lg:col-span-5 space-y-2">
              <div className="flex items-center justify-between text-xs" style={{ color: "var(--text-muted)" }}>
                <span className="inline-flex items-center gap-1.5 font-medium">
                  <ImageIcon className="h-3.5 w-3.5" strokeWidth={1.5} />
                  {t("photoLabel")}
                </span>
                <button type="button" className="hover:underline" onClick={onBack}>
                  {t("backCrop")}
                </button>
              </div>
              <div
                className="rounded-xl overflow-hidden border p-2 flex items-center justify-center"
                style={{ borderColor: "var(--border)", backgroundColor: "var(--surface-muted)" }}
              >
                {/* eslint-disable-next-line @next/next/no-img-element */}
                <img
                  src={previewUrl}
                  alt={t("photoLabel")}
                  className="max-h-72 w-auto rounded-lg object-contain"
                />
              </div>
            </div>
          )}

          <div className={previewUrl ? "lg:col-span-7 space-y-3" : "space-y-3"}>
            <div className="flex items-center justify-between">
              <span className="text-xs font-medium" style={{ color: "var(--text-muted)" }}>
                {t("previewLabel")}
              </span>
              <button
                type="button"
                className="btn-ghost text-xs py-1 px-2"
                onClick={() => setEditing((v) => !v)}
              >
                <Pencil className="h-3.5 w-3.5" strokeWidth={1.5} />
                {editing ? (locale === "en" ? "Hide editor" : "Düzenlemeyi gizle") : (locale === "en" ? "Edit text" : "Düzenle")}
              </button>
            </div>

            <div
              className="rounded-xl p-4 sm:p-5 text-[15px] leading-relaxed border"
              style={{ backgroundColor: "var(--surface-muted)", borderColor: "var(--border)" }}
            >
              <RichMathText text={question.latex || question.plain_text} />
            </div>

            {question.choices?.length > 0 && (
              <div className="space-y-2 pt-1">
                <div className="text-xs font-medium" style={{ color: "var(--text-muted)" }}>
                  {t("choicesTitle")}
                </div>
                <div className="grid grid-cols-1 sm:grid-cols-2 gap-2">
                  {question.choices.map((c) => (
                    <div
                      key={c.label}
                      className="flex items-baseline gap-2.5 rounded-lg border px-3 py-2 text-sm"
                      style={{ borderColor: "var(--border)", backgroundColor: "var(--surface)" }}
                    >
                      <span
                        className="font-mono-num inline-flex h-5 w-5 shrink-0 items-center justify-center rounded text-xs font-semibold"
                        style={{ backgroundColor: "var(--surface-muted)", color: "var(--text-secondary)" }}
                      >
                        {c.label}
                      </span>
                      <div className="min-w-0 flex-1">
                        <RichMathText text={c.latex} />
                      </div>
                    </div>
                  ))}
                </div>
              </div>
            )}

            {editing && (
              <div className="space-y-1.5 pt-1">
                <label htmlFor="latex-editor" className="text-xs font-medium block" style={{ color: "var(--text-secondary)" }}>
                  {t("latexLabel")}
                </label>
                <textarea
                  id="latex-editor"
                  data-testid="latex-editor"
                  rows={4}
                  value={question.latex}
                  onChange={(e) => onQuestionChange({ ...question, latex: e.target.value, plain_text: e.target.value })}
                  className="input-field w-full p-3 text-sm font-mono-num"
                />
              </div>
            )}
          </div>
        </div>

        {isUnknownVisual && question.visual_data && (
          <div
            className="rounded-xl border p-4 space-y-2.5"
            style={{
              borderColor: "color-mix(in srgb, var(--warn) 35%, transparent)",
              backgroundColor: "var(--warn-soft)",
            }}
          >
            <h3 className="text-sm font-medium flex items-center gap-1.5" style={{ color: "var(--warn)" }}>
              <Sparkles className="h-4 w-4" strokeWidth={1.6} />
              {t("seenSummaryTitle")}
            </h3>
            <p className="text-sm leading-relaxed">{question.visual_data.seen_summary}</p>
            <label className="flex items-center gap-2.5 text-sm font-medium cursor-pointer pt-1">
              <input
                type="checkbox"
                checked={summaryConfirmed}
                onChange={(e) => setSummaryConfirmed(e.target.checked)}
                data-testid="confirm-seen-summary"
                className="h-4 w-4 rounded accent-[var(--accent)]"
              />
              <span>{t("seenSummaryCheck")}</span>
            </label>
          </div>
        )}

        {hasUnreadable && (
          <label className="flex items-center gap-2.5 text-sm cursor-pointer">
            <input
              type="checkbox"
              checked={variableSolve}
              onChange={(e) => onVariableSolveChange(e.target.checked)}
              className="h-4 w-4 rounded accent-[var(--accent)]"
            />
            <span>{t("variableSolve")}</span>
          </label>
        )}

        <div className="space-y-2.5 pt-4 border-t" style={{ borderColor: "var(--border)" }}>
          <div className="flex flex-wrap items-center justify-between gap-2">
            <span className="text-xs font-medium" style={{ color: "var(--text-muted)" }}>
              {tm("label")}
            </span>
            {canSaveHistory && (
              <label className="flex items-center gap-2 text-xs cursor-pointer" style={{ color: "var(--text-secondary)" }}>
                <input
                  type="checkbox"
                  checked={saveHistory}
                  onChange={(e) => onSaveHistoryChange(e.target.checked)}
                  className="h-3.5 w-3.5 rounded accent-[var(--accent)]"
                />
                <span>{t("saveHistory")}</span>
              </label>
            )}
          </div>
          <div className="grid grid-cols-1 sm:grid-cols-3 gap-2" role="radiogroup" aria-label={tm("label")}>
            {MODE_META.map(({ id: m, Icon, descKey }) => {
              const selected = mode === m;
              return (
                <button
                  key={m}
                  type="button"
                  role="radio"
                  aria-checked={selected}
                  data-testid={`mode-${m}`}
                  onClick={() => onModeChange(m)}
                  className="text-left rounded-xl px-3.5 py-3 border transition-colors"
                  style={{
                    borderColor: selected ? "var(--accent)" : "var(--border)",
                    backgroundColor: selected ? "var(--accent-soft)" : "var(--surface)",
                  }}
                >
                  <div className="flex items-center gap-2 text-sm font-medium" style={{ color: selected ? "var(--accent)" : "var(--text)" }}>
                    <Icon className="h-4 w-4 shrink-0" strokeWidth={1.6} />
                    <span>{tm(m)}</span>
                  </div>
                  <p className="text-xs mt-1" style={{ color: "var(--text-muted)" }}>
                    {t(descKey)}
                  </p>
                </button>
              );
            })}
          </div>
        </div>

        <div className="flex flex-wrap items-center justify-between gap-3 pt-2">
          <button type="button" className="btn-secondary" onClick={onBack}>
            <ArrowLeft className="h-4 w-4" strokeWidth={1.5} />
            {t("backCrop")}
          </button>
          <button
            type="button"
            className="btn-primary px-6"
            data-testid="solve-btn"
            disabled={blocked}
            onClick={() => onSolve(summaryConfirmed)}
          >
            <span>{t("solveBtn")}</span>
            <ArrowRight className="h-4 w-4" strokeWidth={1.6} />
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
