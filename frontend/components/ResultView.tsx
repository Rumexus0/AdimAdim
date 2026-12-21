"use client";

import { useState } from "react";
import { useLocale, useTranslations } from "next-intl";
import {
  AlertCircle,
  ArrowRight,
  Check,
  Copy,
  FileDown,
  GitFork,
  RotateCcw,
  Share2,
} from "lucide-react";
import { formatValueWithUnit } from "@/lib/format";
import type { ExtractedQuestion, FinalPayload, Mode, Step, Verification } from "@/lib/schemas";
import { MathBlock } from "./MathBlock";
import { RichMathText } from "./RichMathText";
import { StepCard } from "./StepCard";
import { VerificationBadge } from "./VerificationBadge";

interface ResultViewProps {
  questionLatex: string;
  choices?: ExtractedQuestion["choices"];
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
  choices = [],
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
    const ch = finalPayload?.final_answer.choice ? `\n% Choice: ${finalPayload.final_answer.choice}` : "";
    return `${questionLatex}\n\n${stepLines}\n\n% ${t("finalAnswer")}${ch}\n${finalPayload?.final_answer.latex || ""}`;
  };

  const buildPlainDoc = () => {
    const stepLines = steps.map((s) => `${s.index}. ${s.title}: ${s.explanation} [${s.latex}]`).join("\n");
    const ch = finalPayload?.final_answer.choice ? `(${finalPayload.final_answer.choice}) ` : "";
    return `${questionLatex}\n\n${stepLines}\n\n${t("finalAnswer")}: ${ch}${finalPayload?.final_answer.latex || ""}`;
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

  const chosenLetter = finalPayload?.final_answer.choice?.trim().toUpperCase() || null;

  return (
    <div className="space-y-6">
      {assumptions.length > 0 && (
        <div className="card p-4 sm:p-5 text-sm space-y-2">
          <h3 className="text-xs font-medium" style={{ color: "var(--text-muted)" }}>
            {t("assumptions")}
          </h3>
          <ul className="list-disc pl-5 space-y-1" style={{ color: "var(--text-secondary)" }}>
            {assumptions.map((a, i) => (
              <li key={i}>
                <RichMathText text={a} />
              </li>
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
        <div className="flex items-center justify-between">
          <h2 className="font-display text-xl font-medium tracking-tight">{t("steps")}</h2>
          <span className="font-mono-num text-xs" style={{ color: "var(--text-muted)" }}>
            {steps.length} {locale === "en" ? "steps" : "adım"}
          </span>
        </div>
        <div className="space-y-3">
          {steps.map((s, idx) => (
            <StepCard key={s.index} step={s} mode={mode} isLast={idx === steps.length - 1} />
          ))}
        </div>
        {streaming && (
          <p className="text-sm pl-12" style={{ color: "var(--text-muted)" }}>
            {steps.length === 0 ? t("streaming") : t("verifying")}
          </p>
        )}
      </div>

      {verification?.status === "failed" && (
        <div
          role="alert"
          className="card p-4 flex items-start gap-2.5 text-sm font-medium border"
          style={{ backgroundColor: "var(--bad-soft)", color: "var(--bad)", borderColor: "var(--bad)" }}
        >
          <AlertCircle className="h-4 w-4 shrink-0 mt-0.5" strokeWidth={1.7} />
          <span>{t("failedBanner")}</span>
        </div>
      )}

      {verification && finalPayload && (
        <section
          className="card p-5 sm:p-6 space-y-5 enter-rise scroll-mt-24"
          style={{ borderColor: "var(--border-strong)" }}
          data-testid="final-answer-card"
        >
          <div className="flex flex-col sm:flex-row sm:items-start justify-between gap-3">
            <h2 className="font-display text-2xl font-medium tracking-tight">{t("finalAnswer")}</h2>
            <VerificationBadge verification={verification} />
          </div>

          {answerRevealed ? (
            <div className="space-y-4">
              <div
                className="rounded-xl p-5 border flex flex-col sm:flex-row sm:items-center gap-4"
                style={{ backgroundColor: "var(--surface-muted)", borderColor: "var(--border)" }}
              >
                {chosenLetter && (
                  <div className="flex items-center gap-3 shrink-0" data-testid="final-choice-badge">
                    <span
                      className="font-mono-num inline-flex h-12 w-12 items-center justify-center rounded-xl text-2xl font-semibold"
                      style={{ backgroundColor: "var(--primary-bg)", color: "var(--primary-fg)" }}
                    >
                      {chosenLetter}
                    </span>
                    <div className="sm:hidden">
                      <div className="text-xs" style={{ color: "var(--text-muted)" }}>
                        {t("choiceLabel")}
                      </div>
                      <div className="font-medium text-sm">
                        {locale === "en" ? `Option ${chosenLetter}` : `${chosenLetter} şıkkı`}
                      </div>
                    </div>
                  </div>
                )}
                <div className="min-w-0 flex-1 space-y-1">
                  {chosenLetter && (
                    <div className="hidden sm:block text-xs font-medium" style={{ color: "var(--text-muted)" }}>
                      {t("choiceLabel")}: {locale === "en" ? `Option ${chosenLetter}` : `${chosenLetter} şıkkı`}
                    </div>
                  )}
                  <div className="overflow-x-auto text-lg">
                    <MathBlock latex={finalPayload.final_answer.latex} display={!chosenLetter} />
                  </div>
                  {formattedNumeric && (
                    <p className="font-mono-num text-sm font-medium pt-1" data-testid="formatted-numeric" style={{ color: "var(--text-secondary)" }}>
                      {formattedNumeric}
                    </p>
                  )}
                </div>
              </div>

              {choices.length > 0 && chosenLetter && (
                <div className="grid grid-cols-1 sm:grid-cols-2 gap-2">
                  {choices.map((c) => {
                    const isPicked = c.label.trim().toUpperCase().startsWith(chosenLetter);
                    return (
                      <div
                        key={c.label}
                        className="flex items-baseline gap-2.5 rounded-lg border px-3 py-2 text-sm"
                        style={{
                          borderColor: isPicked ? "var(--accent)" : "var(--border)",
                          backgroundColor: isPicked ? "var(--accent-soft)" : "var(--surface)",
                        }}
                      >
                        <span
                          className="font-mono-num inline-flex h-5 w-5 shrink-0 items-center justify-center rounded text-xs font-semibold"
                          style={{
                            backgroundColor: isPicked ? "var(--accent)" : "var(--surface-muted)",
                            color: isPicked ? "var(--primary-fg)" : "var(--text-muted)",
                          }}
                        >
                          {c.label}
                        </span>
                        <span className="min-w-0 flex-1">
                          <RichMathText text={c.latex} />
                        </span>
                      </div>
                    );
                  })}
                </div>
              )}

              {finalPayload.final_answer.parts?.length > 0 && (
                <ul className="space-y-1.5 text-sm">
                  {finalPayload.final_answer.parts.map((p) => (
                    <li key={p.label} className="flex items-baseline gap-2">
                      <strong className="font-mono-num">({p.label})</strong>
                      <RichMathText text={p.latex} />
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
            <div className="space-y-1.5 text-sm">
              <h3 className="font-medium text-xs" style={{ color: "var(--text-muted)" }}>
                {t("variableCases")}
              </h3>
              <ul className="space-y-1">
                {finalPayload.variable_cases.map((vc, i) => (
                  <li key={i} className="flex flex-wrap items-baseline gap-2">
                    <span className="font-medium">{vc.condition}</span>
                    <RichMathText text={vc.result_latex} />
                  </li>
                ))}
              </ul>
            </div>
          )}

          {finalPayload.constants_used?.length > 0 && (
            <p className="font-mono-num text-xs" style={{ color: "var(--text-muted)" }}>
              <strong className="font-sans font-medium">{t("constants")}:</strong>{" "}
              {finalPayload.constants_used.map((c) => `${c.symbol} = ${c.value} ${c.unit}`).join(" · ")}
            </p>
          )}

          <div className="flex flex-wrap items-center gap-2 pt-4 border-t no-print" style={{ borderColor: "var(--border)" }}>
            <button type="button" className="btn-secondary text-xs py-2" onClick={() => copyText(buildLatexDoc(), "latex")}>
              {copied === "latex" ? <Check className="h-3.5 w-3.5" strokeWidth={1.6} /> : <Copy className="h-3.5 w-3.5" strokeWidth={1.5} />}
              {copied === "latex" ? t("copied") : t("copyLatex")}
            </button>
            <button type="button" className="btn-secondary text-xs py-2" onClick={() => copyText(buildPlainDoc(), "text")}>
              {copied === "text" ? <Check className="h-3.5 w-3.5" strokeWidth={1.6} /> : <Copy className="h-3.5 w-3.5" strokeWidth={1.5} />}
              {copied === "text" ? t("copied") : t("copyText")}
            </button>
            <a
              href={`${locale === "en" ? "/en" : ""}/solution/${finalPayload.solution_id}/print`}
              target="_blank"
              rel="noopener"
              className="btn-secondary text-xs py-2"
            >
              <FileDown className="h-3.5 w-3.5" strokeWidth={1.5} />
              {t("pdf")}
            </a>
            <button type="button" className="btn-secondary text-xs py-2" onClick={share}>
              <Share2 className="h-3.5 w-3.5" strokeWidth={1.5} />
              {t("share")}
            </button>
            <button type="button" className="btn-secondary text-xs py-2 ml-auto" onClick={onNew}>
              <RotateCcw className="h-3.5 w-3.5" strokeWidth={1.5} />
              {t("newQuestion")}
            </button>
          </div>
        </section>
      )}

      {finalPayload && (finalPayload.common_mistakes.length > 0 || finalPayload.similar_problem || finalPayload.alternative) && (
        <div className="grid grid-cols-1 md:grid-cols-2 gap-4 items-start">
          {finalPayload.common_mistakes.length > 0 && (
            <div className="card p-5 space-y-2.5 text-sm">
              <h3 className="font-medium text-sm">{t("commonMistakes")}</h3>
              <ul className="list-disc pl-5 space-y-1.5 leading-relaxed" style={{ color: "var(--text-secondary)" }}>
                {finalPayload.common_mistakes.map((m, i) => (
                  <li key={i}>
                    <RichMathText text={m} />
                  </li>
                ))}
              </ul>
            </div>
          )}
          <div className="space-y-4">
            {finalPayload.similar_problem && (
              <div className="card p-5 space-y-3 text-sm">
                <h3 className="font-medium text-sm">{t("similar")}</h3>
                <p className="leading-relaxed" style={{ color: "var(--text-secondary)" }}>
                  <RichMathText text={finalPayload.similar_problem} />
                </p>
                <button type="button" className="btn-secondary text-xs py-2" onClick={() => onSolveSimilar(finalPayload.similar_problem)}>
                  <span>{t("solveSimilar")}</span>
                  <ArrowRight className="h-3.5 w-3.5" strokeWidth={1.5} />
                </button>
              </div>
            )}
            {finalPayload.alternative && (
              <div className="card p-5 space-y-1.5 text-sm">
                <h3 className="font-medium text-sm inline-flex items-center gap-1.5">
                  <GitFork className="h-4 w-4" strokeWidth={1.5} style={{ color: "var(--text-muted)" }} />
                  {t("alternative")}: {finalPayload.alternative.title}
                </h3>
                <p className="leading-relaxed" style={{ color: "var(--text-secondary)" }}>
                  <RichMathText text={finalPayload.alternative.summary} />
                </p>
              </div>
            )}
          </div>
        </div>
      )}
    </div>
  );
}
