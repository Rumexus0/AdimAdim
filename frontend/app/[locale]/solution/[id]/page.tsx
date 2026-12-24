"use client";

import { useEffect, useState } from "react";
import Link from "next/link";
import { useParams, useRouter } from "next/navigation";
import { useLocale } from "next-intl";
import { ArrowLeft, Bookmark, BookmarkCheck } from "lucide-react";
import { ChatPanel, type ChatMessage } from "@/components/ChatPanel";
import { PageHeader } from "@/components/PageHeader";
import { ResultView } from "@/components/ResultView";
import { RichMathText } from "@/components/RichMathText";
import { StepSkeleton } from "@/components/Skeletons";
import { subjectLabel, type Locale } from "@/lib/labels";
import type { ExtractedQuestion, FinalPayload, Mode, QuestionAnalysis, Step, Verification } from "@/lib/schemas";

interface SolutionDoc {
  id: string;
  subject: string;
  topic: string;
  difficulty: "easy" | "medium" | "hard";
  mode: Mode;
  saved: boolean;
  read_only?: boolean;
  share_token?: string | null;
  messages?: ChatMessage[];
  question: ExtractedQuestion;
  solution: {
    topic: string;
    difficulty: "easy" | "medium" | "hard";
    analysis?: QuestionAnalysis | null;
    assumptions: string[];
    steps: Step[];
    final_answer: FinalPayload["final_answer"];
    verification: Verification;
    key_takeaway?: string;
    common_mistakes: string[];
    similar_problem: string;
    alternative?: FinalPayload["alternative"];
    constants_used?: FinalPayload["constants_used"];
    variable_cases?: FinalPayload["variable_cases"];
    fbd_svg?: string | null;
  };
}

export default function SolutionDetailPage() {
  const { id } = useParams<{ id: string }>();
  const router = useRouter();
  const locale = (useLocale() === "en" ? "en" : "tr") as Locale;
  const prefix = locale === "en" ? "/en" : "";
  const isEn = locale === "en";

  const [doc, setDoc] = useState<SolutionDoc | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [decimals, setDecimals] = useState<number | null>(null);
  const [saving, setSaving] = useState(false);

  useEffect(() => {
    const share = typeof window !== "undefined" ? new URLSearchParams(window.location.search).get("share") : null;
    const qs = share ? `?share=${encodeURIComponent(share)}` : "";
    fetch(`/api/solutions/${encodeURIComponent(id)}${qs}`)
      .then(async (r) => {
        if (!r.ok) {
          setError(isEn ? "Solution not found or expired." : "Çözüm bulunamadı veya süresi doldu.");
          return;
        }
        setDoc(await r.json());
      })
      .catch(() => setError(isEn ? "Connection error." : "Bağlantı hatası."));
  }, [id, isEn]);

  const toggleSave = async () => {
    if (!doc) return;
    setSaving(true);
    try {
      const r = await fetch(`/api/solutions/${encodeURIComponent(doc.id)}/save`, {
        method: "PATCH",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ saved: !doc.saved }),
      });
      if (r.ok) {
        const d = await r.json();
        setDoc({ ...doc, saved: Boolean(d.saved) });
      }
    } finally {
      setSaving(false);
    }
  };

  const finalPayload: FinalPayload | null = doc
    ? {
        solution_id: doc.id,
        share_token: doc.share_token ?? null,
        analysis: doc.solution.analysis ?? null,
        final_answer: doc.solution.final_answer,
        key_takeaway: doc.solution.key_takeaway || "",
        common_mistakes: doc.solution.common_mistakes || [],
        similar_problem: doc.solution.similar_problem || "",
        alternative: doc.solution.alternative ?? null,
        constants_used: doc.solution.constants_used || [],
        variable_cases: doc.solution.variable_cases || [],
        fbd_svg: doc.solution.fbd_svg ?? null,
        topic: doc.solution.topic || doc.topic || "",
        difficulty: doc.solution.difficulty || doc.difficulty || "medium",
      }
    : null;

  return (
    <div className="min-h-dvh flex flex-col">
      <PageHeader active="account" decimals={decimals} onDecimalsChange={setDecimals} />

      <main className="mx-auto max-w-5xl w-full flex-1 px-4 sm:px-6 py-8 sm:py-10 space-y-6">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <Link href={doc?.read_only ? prefix || "/" : `${prefix}/account`} className="btn-secondary text-xs">
            <ArrowLeft className="h-3.5 w-3.5" strokeWidth={1.6} />
            <span>{doc?.read_only ? (isEn ? "Solve a question" : "Yeni Soru Çöz") : isEn ? "Back to my questions" : "Sorularıma Dön"}</span>
          </Link>
          {doc && !doc.read_only && (
            <button type="button" disabled={saving} onClick={toggleSave} className="btn-secondary text-xs">
              {doc.saved ? (
                <BookmarkCheck className="h-3.5 w-3.5" strokeWidth={1.6} style={{ color: "var(--accent)" }} />
              ) : (
                <Bookmark className="h-3.5 w-3.5" strokeWidth={1.6} />
              )}
              <span>{doc.saved ? (isEn ? "Saved permanently" : "Kalıcı Kaydedildi") : isEn ? "Save permanently" : "Kalıcı Kaydet"}</span>
            </button>
          )}
        </div>

        {error && (
          <div
            role="alert"
            className="card p-5 text-sm border"
            style={{ backgroundColor: "var(--bad-soft)", borderColor: "var(--bad)", color: "var(--bad)" }}
          >
            {error}
          </div>
        )}

        {!doc && !error && <StepSkeleton count={3} />}

        {doc && finalPayload && (
          <div className="space-y-6 enter-rise">
            <div className="space-y-1.5 pb-3 border-b" style={{ borderColor: "var(--border)" }}>
              <div className="text-xs font-medium" style={{ color: "var(--text-muted)" }}>
                {subjectLabel(doc.subject, locale)}
                {doc.topic ? ` · ${doc.topic}` : ""}
              </div>
              <div className="text-sm leading-relaxed" style={{ color: "var(--text-secondary)" }}>
                <RichMathText text={doc.question.latex || doc.question.plain_text} />
              </div>
            </div>

            <ResultView
              questionLatex={doc.question.latex}
              choices={doc.question.choices}
              assumptions={doc.solution.assumptions || []}
              steps={doc.solution.steps || []}
              verification={doc.solution.verification}
              finalPayload={finalPayload}
              mode="detailed"
              decimals={decimals}
              streaming={false}
              onSolveSimilar={() => router.push(prefix || "/")}
              onNew={() => router.push(prefix || "/")}
            />

            {!doc.read_only && <ChatPanel key={doc.id} solutionId={doc.id} initialMessages={doc.messages || []} />}
          </div>
        )}
      </main>
    </div>
  );
}
