"use client";

import { useEffect, useState } from "react";
import { useParams } from "next/navigation";
import { MathBlock } from "@/components/MathBlock";
import { VerificationBadge } from "@/components/VerificationBadge";
import type { Step, Verification } from "@/lib/schemas";

interface SolutionDoc {
  question: { latex: string };
  solution: {
    topic: string;
    assumptions: string[];
    steps: Step[];
    final_answer: { latex: string };
    verification: Verification;
    common_mistakes: string[];
    similar_problem: string;
  };
}

export default function PrintSolutionPage() {
  const { id } = useParams<{ id: string }>();
  const [doc, setDoc] = useState<SolutionDoc | null>(null);

  useEffect(() => {
    fetch(`/api/solutions/${encodeURIComponent(id)}`)
      .then((r) => (r.ok ? r.json() : null))
      .then((d) => setDoc(d));
  }, [id]);

  if (!doc) {
    return <main className="p-8 text-sm">Çözüm yükleniyor...</main>;
  }

  return (
    <main className="mx-auto max-w-3xl p-8 space-y-6 bg-white text-black">
      <div className="flex items-center justify-between border-b pb-4">
        <div>
          <h1 className="text-xl font-bold">AdimAdim AI — Çözüm Raporu</h1>
          <p className="text-xs text-slate-600">{doc.solution.topic}</p>
        </div>
        <button type="button" className="btn-primary text-xs no-print" onClick={() => window.print()}>
          PDF olarak kaydet / Yazdır
        </button>
      </div>

      <section className="space-y-2">
        <h2 className="font-bold text-sm uppercase text-slate-600">Soru</h2>
        <MathBlock latex={doc.question.latex} />
      </section>

      <section className="space-y-3">
        <h2 className="font-bold text-sm uppercase text-slate-600">Adımlar</h2>
        {doc.solution.steps.map((s) => (
          <div key={s.index} className="border rounded-lg p-3 space-y-1">
            <div className="font-semibold text-sm">
              {s.index}. {s.title} {s.rule_used ? `(${s.rule_used})` : ""}
            </div>
            <p className="text-xs">{s.explanation}</p>
            {s.latex && <MathBlock latex={s.latex} />}
          </div>
        ))}
      </section>

      <section className="border-t pt-4 space-y-2">
        <div className="flex items-center justify-between">
          <h2 className="font-bold text-sm uppercase text-slate-600">Nihai Cevap</h2>
          <VerificationBadge verification={doc.solution.verification} />
        </div>
        <MathBlock latex={doc.solution.final_answer.latex} />
      </section>
    </main>
  );
}
