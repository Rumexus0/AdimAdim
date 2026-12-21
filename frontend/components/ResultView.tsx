"use client";

import { useState } from "react";
import { useLocale, useTranslations } from "next-intl";
import { formatValueWithUnit } from "@/lib/format";
import type { FinalPayload, Mode, Step, Verification } from "@/lib/schemas";
import { MathBlock } from "./MathBlock";
import { StepCard } from "./StepCard";
import { VerificationBadge } from "./VerificationBadge";

interface ResultViewProps {
  questionLatex: string;
  assumptions: string[];
  steps: Step[];
  verification: Verification | null;
  finalPayload: FinalPayload | null;
  mode: Mode;
  decimals: number | null;
  streaming: boolean;
  onSolveSimilar: (latex: string) => void;
  onNew: () => void;
}

export function ResultView({
  questionLatex,
  assumptions,
  steps,
  verification,
  finalPayload,
  mode,
  decimals,
  streaming,
  onSolveSimilar,
  onNew,
}: ResultViewProps) {
  const t = useTranslations("solution");
  const locale = (useLocale() === "en" ? "en" : "tr") as "tr" | "en";
  const [answerRevealed, setAnswerRevealed] = useState(mode !== "tutor");
  const [copied, setCopied] = useState<"latex" | "text" | null>(null);

  const copyText = async (text: string, kind: "latex" | "text") => {
    try {
      await navigator.clipboard.writeText(text);
      setCopied(kind);
      setTimeout(() => setCopied(null), 1800);
    } catch {
      // ignore
    }
  };

  const buildLatexDoc = () => {
    const stepLines = steps.map((s) => `% ${s.index}. ${s.title}\n${s.latex}`).join("\n\n");
    return `${questionLatex}\n\n${stepLines}\n\n% ${t("finalAnswer")}\n${finalPayload?.final_answer.latex || ""}`;
  };

  const buildPlainDoc = () => {
    const stepLines = steps.map((s) => `${s.index}. ${s.title}: ${s.explanation} [${s.latex}]`).join("\n");
    return `${questionLatex}\n\n${stepLines}\n\n${t("finalAnswer")}: ${finalPayload?.final_answer.latex || ""}`;
  };

  const share = async () => {
    const text = buildPlainDoc();
    if (typeof navigator !== "undefined" && navigator.share) {
      try {
        await navigator.share({ title: "AdimAdim AI", text });
        return;
      } catch {
        // fallback to clipboard
      }
    }
    await copyText(text, "text");
  };

  const formattedNumeric = finalPayload
    ? formatValueWithUnit(finalPayload.final_answer.value, finalPayload.final_answer.unit, locale, {
        decimals,
        sigFigs: finalPayload.final_answer.sig_figs,
      })
    : "";

  return (
    <div className="space-y-4">
      {assumptions.length > 0 && (
        <div className="card p-4 text-sm space-y-1">
          <h3 className="font-semibold text-xs uppercase tracking-wide" style={{ color: "var(--text-muted)" }}>
            {t("assumptions")}
          </h3>
          <ul className="list-disc pl-5 space-y-0.5">
            {assumptions.map((a, i) => (
              <li key={i}>{a}</li>
            ))}
          </ul>
        </div>
      )}

      {finalPayload?.fbd_svg && (
        <div className="card p-4 flex justify-center" aria-label="Free body diagram">
          <div className="max-w-xs w-full" dangerouslySetInnerHTML={{ __html: finalPayload.fbd_svg }} />
        </div>
      )}

      <div className="space-y-3">
        <h2 className="text-base font-bold">{t("steps")}</h2>
        {steps.map((s) => (
          <StepCard key={s.index} step={s} mode={mode} />
        ))}
        {streaming && (
          <p className="text-sm animate-pulse" style={{ color: "var(--text-muted)" }}>
            {steps.length === 0 ? t("streaming") : t("verifying")}
          </p>
        )}
      </div>

      {verification?.status === "failed" && (
        <div
          role="alert"
          className="card p-4 text-sm font-semibold"
          style={{ backgroundColor: "var(--bad-soft)", color: "var(--bad)", borderColor: "var(--bad)" }}
        >
          {t("failedBanner")}
        </div>
      )}

      {verification && finalPayload && (
        <div className="card p-5 space-y-4" data-testid="final-answer-card">
          <div className="flex flex-wrap items-start justify-between gap-3">
            <h2 className="text-base font-bold">{t("finalAnswer")}</h2>
            <VerificationBadge verification={verification} />
          </div>

          {answerRevealed ? (
            <div className="space-y-2">
              <div className="rounded-lg p-4 overflow-x-auto" style={{ backgroundColor: "var(--surface-muted)" }}>
                <MathBlock latex={finalPayload.final_answer.latex} />
              </div>
              {formattedNumeric && (
                <p className="text-sm font-medium" data-testid="formatted-numeric">
                  {formattedNumeric}
                </p>
              )}
              {finalPayload.final_answer.parts?.length > 0 && (
                <ul className="space-y-1 text-sm pt-1">
                  {finalPayload.final_answer.parts.map((p) => (
                    <li key={p.label} className="flex items-center gap-2">
                      <strong>({p.label})</strong>
                      <MathBlock latex={p.latex} display={false} />
                    </li>
                  ))}
                </ul>
              )}
            </div>
          ) : (
            <button type="button" className="btn-primary text-sm" data-testid="show-answer-btn" onClick={() => setAnswerRevealed(true)}>
              {t("showAnswer")}
            </button>
          )}

          {finalPayload.variable_cases?.length > 0 && (
            <div className="space-y-1 text-sm">
              <h3 className="font-semibold text-xs">{t("variableCases")}</h3>
              <ul className="space-y-1">
                {finalPayload.variable_cases.map((vc, i) => (
                  <li key={i} className="flex items-center gap-2">
                    <span className="font-medium">{vc.condition}</span>
                    <MathBlock latex={vc.result_latex} display={false} />
                  </li>
                ))}
              </ul>
            </div>
          )}

          {finalPayload.constants_used?.length > 0 && (
            <div className="text-xs" style={{ color: "var(--text-muted)" }}>
              <strong>{t("constants")}:</strong>{" "}
              {finalPayload.constants_used.map((c) => `${c.symbol} = ${c.value} ${c.unit}`).join(", ")}
            </div>
          )}

          <div className="flex flex-wrap gap-2 pt-2 border-t no-print" style={{ borderColor: "var(--border)" }}>
            <button type="button" className="btn-secondary text-xs" onClick={() => copyText(buildLatexDoc(), "latex")}>
              {copied === "latex" ? t("copied") : t("copyLatex")}
            </button>
            <button type="button" className="btn-secondary text-xs" onClick={() => copyText(buildPlainDoc(), "text")}>
              {copied === "text" ? t("copied") : t("copyText")}
            </button>
            <a
              href={`${locale === "en" ? "/en" : ""}/solution/${finalPayload.solution_id}/print`}
              target="_blank"
              rel="noopener"
              className="btn-secondary text-xs inline-flex items-center"
            >
              {t("pdf")}
            </a>
            <button type="button" className="btn-secondary text-xs" onClick={share}>
              {t("share")}
            </button>
            <button type="button" className="btn-secondary text-xs ml-auto" onClick={onNew}>
              {t("newQuestion")}
            </button>
          </div>
        </div>
      )}

      {finalPayload && (finalPayload.common_mistakes.length > 0 || finalPayload.similar_problem || finalPayload.alternative) && (
        <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
          {finalPayload.common_mistakes.length > 0 && (
            <div className="card p-4 space-y-2 text-sm">
              <h3 className="font-bold">{t("commonMistakes")}</h3>
              <ul className="list-disc pl-5 space-y-1">
                {finalPayload.common_mistakes.map((m, i) => (
                  <li key={i}>{m}</li>
                ))}
              </ul>
            </div>
          )}
          <div className="space-y-4">
            {finalPayload.similar_problem && (
              <div className="card p-4 space-y-2 text-sm">
                <h3 className="font-bold">{t("similar")}</h3>
                <MathBlock latex={finalPayload.similar_problem} display={false} />
                <div>
                  <button type="button" className="btn-secondary text-xs mt-1" onClick={() => onSolveSimilar(finalPayload.similar_problem)}>
                    {t("solveSimilar")}
                  </button>
                </div>
              </div>
            )}
            {finalPayload.alternative && (
              <div className="card p-4 space-y-1 text-sm">
                <h3 className="font-bold">{t("alternative")}: {finalPayload.alternative.title}</h3>
                <p style={{ color: "var(--text-muted)" }}>{finalPayload.alternative.summary}</p>
              </div>
            )}
          </div>
        </div>
      )}
    </div>
  );
}
