"use client";

import { useState } from "react";
import { useTranslations } from "next-intl";
import type { Mode, Step } from "@/lib/schemas";
import { MathBlock } from "./MathBlock";

interface StepCardProps {
  step: Step;
  mode: Mode;
  defaultOpen?: boolean;
}

export function StepCard({ step, mode, defaultOpen = true }: StepCardProps) {
  const t = useTranslations("solution");
  const [hintOpen, setHintOpen] = useState(mode === "tutor");
  const [revealed, setRevealed] = useState(mode !== "tutor");

  return (
    <details
      open={defaultOpen}
      className="card p-4 transition-all"
      data-testid={`step-card-${step.index}`}
    >
      <summary className="cursor-pointer list-none flex items-center justify-between gap-3 font-semibold">
        <span className="flex items-center gap-2.5">
          <span
            className="inline-flex h-7 w-7 shrink-0 items-center justify-center rounded-full text-sm font-bold"
            style={{ backgroundColor: "var(--accent-soft)", color: "var(--accent)" }}
          >
            {step.index}
          </span>
          <span>{step.title}</span>
          {step.is_unit_conversion && (
            <span
              className="rounded-full px-2 py-0.5 text-xs font-medium"
              style={{ backgroundColor: "var(--warn-soft)", color: "var(--warn)" }}
            >
              {t("unitConv")}
            </span>
          )}
        </span>
        {mode !== "short" && step.rule_used && (
          <span
            className="hidden sm:inline rounded-md px-2 py-0.5 text-xs font-medium"
            style={{ backgroundColor: "var(--surface-muted)", color: "var(--text-muted)" }}
          >
            {step.rule_used}
          </span>
        )}
      </summary>

      <div className="mt-3 space-y-2.5 border-t pt-3" style={{ borderColor: "var(--border)" }}>
        {mode === "tutor" && step.hint && (
          <div
            className="rounded-lg p-3 text-sm"
            style={{ backgroundColor: "var(--warn-soft)", color: "var(--text)" }}
          >
            <button
              type="button"
              className="font-semibold underline underline-offset-2"
              onClick={() => setHintOpen((v) => !v)}
            >
              {t("hint")}
            </button>
            {hintOpen && <p className="mt-1">{step.hint}</p>}
          </div>
        )}

        {revealed ? (
          <>
            <p className="text-sm leading-relaxed">{step.explanation}</p>
            {step.latex && (
              <div
                className="rounded-lg px-3 py-2 overflow-x-auto"
                style={{ backgroundColor: "var(--surface-muted)" }}
              >
                <MathBlock latex={step.latex} />
              </div>
            )}
            {mode !== "short" && step.rule_used && (
              <p className="text-xs sm:hidden" style={{ color: "var(--text-muted)" }}>
                <strong>{t("rule")}:</strong> {step.rule_used}
              </p>
            )}
          </>
        ) : (
          <button type="button" className="btn-secondary text-sm" onClick={() => setRevealed(true)}>
            {t("showNextStep")}
          </button>
        )}
      </div>
    </details>
  );
}
