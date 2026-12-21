"use client";

import { useEffect, useState } from "react";
import Link from "next/link";
import { useLocale } from "next-intl";
import { ArrowLeft, Bookmark, FileDown } from "lucide-react";
import { PageHeader } from "@/components/PageHeader";
import { RichMathText } from "@/components/RichMathText";
import { StepSkeleton } from "@/components/Skeletons";
import { subjectLabel, type Locale } from "@/lib/labels";

interface HistoryItem {
  id: string;
  subject: string;
  topic: string;
  verification_status: string;
  latex: string;
  final_latex: string;
  created_at: string;
}

const VER_STYLE: Record<string, { bg: string; fg: string; tr: string; en: string }> = {
  verified: { bg: "var(--ok-soft)", fg: "var(--ok)", tr: "Doğrulandı", en: "Verified" },
  partial: { bg: "var(--warn-soft)", fg: "var(--warn)", tr: "Kısmi doğrulama", en: "Partially verified" },
  failed: { bg: "var(--bad-soft)", fg: "var(--bad)", tr: "Başarısız", en: "Failed" },
  unverified: { bg: "var(--surface-muted)", fg: "var(--text-muted)", tr: "Doğrulanamadı", en: "Unverified" },
};

export default function HistoryPage() {
  const locale = (useLocale() === "en" ? "en" : "tr") as Locale;
  const prefix = locale === "en" ? "/en" : "";
  const isEn = locale === "en";

  const [items, setItems] = useState<HistoryItem[]>([]);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    fetch("/api/history")
      .then((r) => (r.ok ? r.json() : { items: [] }))
      .then((d) => setItems(d.items || []))
      .catch(() => setItems([]))
      .finally(() => setLoading(false));
  }, []);

  return (
    <div className="min-h-screen flex flex-col">
      <PageHeader active="history" />

      <main className="mx-auto max-w-4xl w-full flex-1 px-4 sm:px-6 py-8 sm:py-10 space-y-6">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div className="space-y-1">
            <h1 className="font-display text-3xl font-medium tracking-tight">
              {isEn ? "Saved Solutions" : "Kaydedilen Çözümler"}
            </h1>
            <p className="text-sm" style={{ color: "var(--text-muted)" }}>
              {isEn
                ? "Review and export solutions saved to your account."
                : "Hesabına kaydettiğin çözümlere buradan ulaşıp PDF olarak indirebilirsin."}
            </p>
          </div>
          <Link href={prefix || "/"} className="btn-secondary text-xs">
            <ArrowLeft className="h-3.5 w-3.5" strokeWidth={1.6} />
            <span>{isEn ? "Solve question" : "Soru Çöz"}</span>
          </Link>
        </div>

        {loading ? (
          <StepSkeleton count={3} />
        ) : items.length === 0 ? (
          <div className="card p-8 sm:p-10 text-center space-y-3 enter-rise">
            <div
              className="mx-auto inline-flex h-11 w-11 items-center justify-center rounded-full"
              style={{ backgroundColor: "var(--surface-muted)", color: "var(--text-muted)" }}
            >
              <Bookmark className="h-5 w-5" strokeWidth={1.5} />
            </div>
            <div className="space-y-1 max-w-md mx-auto">
              <p className="font-medium text-sm">
                {isEn ? "No saved solutions yet" : "Henüz kaydedilmiş çözüm yok"}
              </p>
              <p className="text-xs leading-relaxed" style={{ color: "var(--text-muted)" }}>
                {isEn
                  ? "Sign in and check 'Save solution to my history' before solving a question."
                  : "Giriş yapıp soruyu çözmeden önce 'Çözümü geçmişime kaydet' seçeneğini işaretleyebilirsin."}
              </p>
            </div>
            <div className="pt-1">
              <Link href={prefix || "/"} className="btn-primary text-xs">
                {isEn ? "Solve your first question" : "İlk soruyu çöz"}
              </Link>
            </div>
          </div>
        ) : (
          <div className="space-y-3 enter-rise">
            {items.map((it) => {
              const badge = VER_STYLE[it.verification_status] || VER_STYLE.unverified;
              return (
                <article key={it.id} className="card p-5 space-y-3 hover:border-[var(--border-strong)] transition-colors">
                  <div className="flex flex-wrap items-center justify-between gap-2 text-xs">
                    <div className="flex flex-wrap items-center gap-2">
                      <span
                        className="inline-flex items-center rounded-md px-2 py-0.5 font-medium border"
                        style={{
                          backgroundColor: "var(--surface-muted)",
                          borderColor: "var(--border)",
                          color: "var(--text-secondary)",
                        }}
                      >
                        {subjectLabel(it.subject, locale)}
                        {it.topic ? ` · ${it.topic}` : ""}
                      </span>
                      <span
                        className="inline-flex items-center rounded-md px-2 py-0.5 font-medium"
                        style={{ backgroundColor: badge.bg, color: badge.fg }}
                      >
                        {isEn ? badge.en : badge.tr}
                      </span>
                    </div>
                    <Link
                      href={`${prefix}/solution/${it.id}/print`}
                      className="btn-ghost text-xs py-1 px-2"
                      style={{ color: "var(--accent)" }}
                    >
                      <FileDown className="h-3.5 w-3.5" strokeWidth={1.6} />
                      <span>{isEn ? "Print / PDF" : "Yazdır / PDF"}</span>
                    </Link>
                  </div>
                  <div className="text-sm leading-relaxed" style={{ color: "var(--text)" }}>
                    <RichMathText text={it.latex} />
                  </div>
                </article>
              );
            })}
          </div>
        )}
      </main>
    </div>
  );
}
