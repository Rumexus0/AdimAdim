"use client";

import { useState } from "react";
import { useLocale, useTranslations } from "next-intl";
import { ArrowRightLeft, ChevronDown, Compass, Lightbulb } from "lucide-react";
import type { Mode, Step } from "@/lib/schemas";
import { MathBlock } from "./MathBlock";
import { RichMathText } from "./RichMathText";

interface StepCardProps {
  step: Step;
  mode: Mode;
  isLast?: boolean;
  defaultOpen?: boolean;
}

export function StepCard({ step, mode, isLast = false, defaultOpen = true }: StepCardProps) {
  const t = useTranslations("solution");
  const isEn = useLocale() === "en";
  const [hintOpen, setHintOpen] = useState(mode === "tutor");
  const [revealed, setRevealed] = useState(mode !== "tutor");

  const stepLatex = (step.latex || "").trim();
  const isProseStepLatex =
    stepLatex.includes("$") ||
    (/[çğıİöşüÇĞÖŞÜ]/.test(stepLatex) && !stepLatex.includes("\\")) ||
    (stepLatex.includes(" ") && !/[\\^_{}=+\-*/<>]/.test(stepLatex));

  return (
    <div className="relative pl-10 sm:pl-12 scroll-mt-24">
      {!isLast && (
        <span
          aria-hidden="true"
          className="absolute left-[15px] sm:left-[17px] top-9 bottom-[-12px] w-px"
          style={{ backgroundColor: "var(--border-strong)" }}
        />
      )}
      <span
        aria-hidden="true"
        className="font-mono-num absolute left-0 top-3.5 inline-flex h-8 w-8 sm:h-9 sm:w-9 items-center justify-center rounded-full text-xs sm:text-sm font-medium border"
        style={{
          backgroundColor: "var(--surface)",
          borderColor: "var(--border-strong)",
          color: "var(--accent)",
        }}
      >
        {step.index}
      </span>

      <details
        open={defaultOpen}
        className="card group px-4 sm:px-5 py-3.5 enter-rise"
        data-testid={`step-card-${step.index}`}
      >
        <summary className="cursor-pointer list-none flex items-center justify-between gap-3 select-none">
          <span className="flex flex-wrap items-center gap-2 min-w-0">
            <span className="font-medium text-[15px] leading-snug">{step.title}</span>
            {step.is_unit_conversion && (
              <span
                className="inline-flex items-center gap-1 rounded-md px-2 py-0.5 text-[11px] font-medium"
                style={{ backgroundColor: "var(--warn-soft)", color: "var(--warn)" }}
              >
                <ArrowRightLeft className="h-3 w-3" strokeWidth={1.6} />
                {t("unitConv")}
              </span>
            )}
          </span>
          <span className="flex items-center gap-2 shrink-0">
            {mode !== "short" && step.rule_used && (
              <span
                className="hidden sm:inline rounded-md px-2 py-0.5 text-xs border"
                style={{
                  backgroundColor: "var(--surface-muted)",
                  borderColor: "var(--border)",
                  color: "var(--text-muted)",
                }}
              >
                {step.rule_used}
              </span>
            )}
            <ChevronDown
              className="h-4 w-4 transition-transform duration-150 group-open:rotate-180"
              style={{ color: "var(--text-muted)" }}
              strokeWidth={1.6}
            />
          </span>
        </summary>

        <div className="mt-3.5 space-y-3 border-t pt-3.5" style={{ borderColor: "var(--border)" }}>
          {mode === "tutor" && step.hint && (
            <div
              className="rounded-lg p-3 text-sm border"
              style={{
                backgroundColor: "var(--warn-soft)",
                borderColor: "color-mix(in srgb, var(--warn) 22%, transparent)",
              }}
            >
              <button
                type="button"
                className="inline-flex items-center gap-1.5 font-medium text-xs"
                style={{ color: "var(--warn)" }}
                onClick={() => setHintOpen((v) => !v)}
              >
                <Lightbulb className="h-3.5 w-3.5" strokeWidth={1.6} />
                {t("hint")}
              </button>
              {hintOpen && (
                <p className="mt-1.5 text-sm leading-relaxed" style={{ color: "var(--text)" }}>
                  <RichMathText text={step.hint} />
                </p>
              )}
            </div>
          )}

          {revealed ? (
            <>
              {mode !== "short" && step.why && (
                <div
                  className="flex items-start gap-2 rounded-lg px-3 py-2 text-xs leading-relaxed border"
                  style={{
                    backgroundColor: "var(--accent-soft)",
                    borderColor: "color-mix(in srgb, var(--accent) 22%, transparent)",
                    color: "var(--text)",
                  }}
                >
                  <Compass className="h-3.5 w-3.5 shrink-0 mt-0.5" strokeWidth={1.7} style={{ color: "var(--accent)" }} />
                  <div>
                    <strong className="font-semibold mr-1" style={{ color: "var(--accent)" }}>
                      {isEn ? "Why this step?" : "Neden bu adım?"}
                    </strong>
                    <RichMathText text={step.why} />
                  </div>
                </div>
              )}
              <p className="text-sm leading-relaxed" style={{ color: "var(--text-secondary)" }}>
                <RichMathText text={step.explanation} />
              </p>
              {stepLatex && (
                <div
                  className="rounded-lg px-4 py-3 overflow-x-auto border"
                  style={{ backgroundColor: "var(--surface-muted)", borderColor: "var(--border)" }}
                >
                  {isProseStepLatex ? <RichMathText text={stepLatex} /> : <MathBlock latex={stepLatex} />}
                </div>
              )}
              {mode !== "short" && step.rule_used && (
                <p className="text-xs sm:hidden" style={{ color: "var(--text-muted)" }}>
                  <strong>{t("rule")}:</strong> {step.rule_used}
                </p>
              )}
            </>
          ) : (
            <button type="button" className="btn-secondary text-xs" onClick={() => setRevealed(true)}>
              {t("showNextStep")}
            </button>
          )}
        </div>
      </details>
    </div>
  );
}
