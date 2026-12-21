"use client";

import { useEffect, useState } from "react";
import { useParams } from "next/navigation";
import { FileDown } from "lucide-react";
import { BrandMark } from "@/components/BrandMark";
import { MathBlock } from "@/components/MathBlock";
import { RichMathText } from "@/components/RichMathText";
import { VerificationBadge } from "@/components/VerificationBadge";
import type { QuestionAnalysis, Step, Verification } from "@/lib/schemas";

interface SolutionDoc {
  question: { latex: string };
  solution: {
    topic: string;
    analysis?: QuestionAnalysis | null;
    assumptions: string[];
    steps: Step[];
    final_answer: { latex: string; choice?: string | null };
    verification: Verification;
    common_mistakes: string[];
    similar_problem: string;
  };
}

export default function PrintSolutionPage() {
  const { id } = useParams<{ id: string }>();
  const [doc, setDoc] = useState<SolutionDoc | null>(null);

  useEffect(() => {
    const share = typeof window !== "undefined" ? new URLSearchParams(window.location.search).get("share") : null;
    const qs = share ? `?share=${encodeURIComponent(share)}` : "";
    fetch(`/api/solutions/${encodeURIComponent(id)}${qs}`)
      .then((r) => (r.ok ? r.json() : null))
      .then((d) => setDoc(d));
  }, [id]);

  if (!doc) {
    return <main className="p-8 text-sm">Çözüm yükleniyor...</main>;
  }

  return (
    <main className="mx-auto max-w-3xl p-8 space-y-6 bg-white text-black">
      <div className="flex items-center justify-between border-b border-neutral-300 pb-4">
        <div className="flex items-center gap-3">
          <BrandMark />
          <div>
            <h1 className="font-display text-xl font-semibold">AdimAdim AI — Çözüm Raporu</h1>
            <p className="text-xs text-neutral-600">{doc.solution.topic}</p>
          </div>
        </div>
        <button type="button" className="btn-primary text-xs no-print" onClick={() => window.print()}>
          <FileDown className="h-3.5 w-3.5" strokeWidth={1.6} />
          <span>PDF olarak kaydet / Yazdır</span>
        </button>
      </div>

      <section className="space-y-2">
        <h2 className="font-semibold text-xs text-neutral-500">Soru</h2>
        <div className="text-sm leading-relaxed">
          <RichMathText text={doc.question.latex} />
        </div>
      </section>

      {doc.solution.analysis?.question_intent && (
        <section className="rounded-lg border border-neutral-200 p-4 space-y-1.5 text-xs">
          <h2 className="font-semibold text-neutral-700">Soru Analizi</h2>
          <p className="text-neutral-800">
            <RichMathText text={doc.solution.analysis.question_intent} />
          </p>
          {doc.solution.analysis.is_negative_stem && (
            <p className="font-medium text-amber-800">Dikkat: Olumsuz soru kökü.</p>
          )}
        </section>
      )}

      <section className="space-y-3">
        <h2 className="font-semibold text-xs text-neutral-500">Adımlar</h2>
        {doc.solution.steps.map((s) => (
          <div key={s.index} className="border border-neutral-200 rounded-lg p-3.5 space-y-1.5">
            <div className="font-semibold text-sm">
              {s.index}. {s.title} {s.rule_used ? `(${s.rule_used})` : ""}
            </div>
            <div className="text-xs leading-relaxed text-neutral-800">
              <RichMathText text={s.explanation} />
            </div>
            {s.latex && (
              <div className="pt-1 text-sm">
                <RichMathText text={s.latex.includes("$") ? s.latex : `$$${s.latex}$$`} />
              </div>
            )}
          </div>
        ))}
      </section>

      <section className="border-t border-neutral-300 pt-4 space-y-2">
        <div className="flex items-center justify-between">
          <h2 className="font-semibold text-xs text-neutral-500">Nihai Cevap</h2>
          <VerificationBadge verification={doc.solution.verification} />
        </div>
        <div className="text-base font-semibold">
          {doc.solution.final_answer.choice ? `(${doc.solution.final_answer.choice}) ` : ""}
          {/[\\^_{}=+\-*/<>]/.test(doc.solution.final_answer.latex) && !doc.solution.final_answer.latex.includes("$") ? (
            <MathBlock latex={doc.solution.final_answer.latex} display={false} />
          ) : (
            <RichMathText text={doc.solution.final_answer.latex} />
          )}
        </div>
      </section>

      {doc.solution.analysis?.option_analyses?.length ? (
        <section className="space-y-1.5 text-xs">
          <h2 className="font-semibold text-neutral-500">Şık Analizi</h2>
          <ul className="space-y-1">
            {doc.solution.analysis.option_analyses.map((oa) => (
              <li key={oa.label}>
                <strong>{oa.label})</strong> [{oa.verdict === "correct" ? "Doğru" : "Yanlış"}]{" "}
                <RichMathText text={oa.reason} />
              </li>
            ))}
          </ul>
        </section>
      ) : null}
    </main>
  );
}
