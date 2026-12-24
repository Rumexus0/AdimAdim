"use client";

import { useEffect, useState } from "react";
import Link from "next/link";
import { useLocale } from "next-intl";
import { AlertTriangle, ArrowLeft } from "lucide-react";
import { PageHeader } from "@/components/PageHeader";
import { StepSkeleton } from "@/components/Skeletons";
import { subjectLabel, type Locale } from "@/lib/labels";

interface AdminOverview {
  counts: {
    registered_users?: number;
    active_users_with_solutions: number;
    total_solutions: number;
    failed_requests: number;
    feedback_up: number;
    feedback_down: number;
  };
  latency: { avg_ms: number; p95_ms: number };
  budget: {
    today_usd: number;
    daily_limit_usd: number;
    warn_threshold_usd: number;
    warning_active: boolean;
    exceeded: boolean;
    total_usd: number;
  };
  recent_feedback: Array<{ id: number; solution_id: string; rating: string; category?: string; comment?: string; created_at?: string }>;
  review_queue: Array<{
    id: string;
    subject: string;
    topic: string;
    verification_status: string;
    has_unreadable: boolean;
    question_text: string;
    verification_detail: string;
  }>;
}

export default function AdminPage() {
  const locale = (useLocale() === "en" ? "en" : "tr") as Locale;
  const prefix = locale === "en" ? "/en" : "";
  const isEn = locale === "en";

  const [data, setData] = useState<AdminOverview | null>(null);
  const [err, setErr] = useState<string | null>(null);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    fetch("/api/admin")
      .then(async (r) => {
        if (!r.ok) {
          setErr(
            r.status === 403
              ? isEn
                ? "This page is restricted to admin accounts."
                : "Bu sayfa yalnızca yönetici hesaplarına açıktır."
              : isEn
              ? "Failed to load admin metrics."
              : "Veriler yüklenemedi."
          );
          return;
        }
        setData(await r.json());
      })
      .catch(() => setErr(isEn ? "Connection error." : "Bağlantı hatası."))
      .finally(() => setLoading(false));
  }, [isEn]);

  const kpis = data
    ? [
        { label: isEn ? "Registered Users" : "Kayıtlı Kullanıcı", value: String(data.counts.registered_users ?? 0) },
        { label: isEn ? "Total Solutions" : "Toplam Çözüm", value: String(data.counts.total_solutions) },
        { label: isEn ? "Failed Requests" : "Başarısız İstek", value: String(data.counts.failed_requests) },
        { label: isEn ? "Avg / p95 Latency" : "Ort. / p95 Süre", value: `${data.latency.avg_ms} / ${data.latency.p95_ms} ms` },
        { label: isEn ? "Today's Cost" : "Bugünkü Maliyet", value: `$${data.budget.today_usd.toFixed(4)}` },
        { label: isEn ? "Total Cost" : "Toplam Maliyet", value: `$${data.budget.total_usd.toFixed(4)}` },
        { label: isEn ? "Helpful / Not" : "Beğeni / Beğenmeme", value: `${data.counts.feedback_up} / ${data.counts.feedback_down}` },
      ]
    : [];

  return (
    <div className="min-h-dvh flex flex-col">
      <PageHeader active="admin" />

      <main className="mx-auto max-w-5xl w-full flex-1 px-4 sm:px-6 py-8 sm:py-10 space-y-6">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <h1 className="font-display text-3xl font-medium tracking-tight">
            {isEn ? "Admin Dashboard" : "Yönetim Paneli"}
          </h1>
          <Link href={prefix || "/"} className="btn-secondary text-xs">
            <ArrowLeft className="h-3.5 w-3.5" strokeWidth={1.6} />
            <span>{isEn ? "Home" : "Ana Sayfa"}</span>
          </Link>
        </div>

        {loading && <StepSkeleton count={2} />}

        {err && (
          <div
            role="alert"
            className="card p-5 text-sm border"
            style={{ backgroundColor: "var(--bad-soft)", borderColor: "var(--bad)", color: "var(--bad)" }}
          >
            {err}
          </div>
        )}

        {data && (
          <div className="space-y-6 enter-rise">
            {data.budget.warning_active && (
              <div
                className="card p-4 flex items-center gap-2.5 text-sm font-medium border"
                style={{ backgroundColor: "var(--warn-soft)", borderColor: "var(--warn)", color: "var(--warn)" }}
              >
                <AlertTriangle className="h-4 w-4 shrink-0" strokeWidth={1.7} />
                <span>
                  {isEn ? "Daily spend threshold reached:" : "Günlük harcama uyarı eşiği aşıldı:"}{" "}
                  <span className="font-mono-num">
                    ${data.budget.today_usd.toFixed(4)} / ${data.budget.daily_limit_usd}
                  </span>
                </span>
              </div>
            )}

            <div className="grid grid-cols-2 md:grid-cols-4 gap-3">
              {kpis.map((k) => (
                <div key={k.label} className="card p-4 space-y-1.5">
                  <div className="text-xs font-medium" style={{ color: "var(--text-muted)" }}>
                    {k.label}
                  </div>
                  <div className="font-mono-num text-xl font-semibold" style={{ color: "var(--text)" }}>
                    {k.value}
                  </div>
                </div>
              ))}
            </div>

            <section className="card p-5 space-y-3">
              <h2 className="text-sm font-semibold">
                {isEn
                  ? "Review Queue (Unverified / Failed / Unreadable — text only)"
                  : "İnceleme Kuyruğu (Doğrulanamayan / Başarısız / Okunamadı — görselsiz)"}
              </h2>
              {data.review_queue.length === 0 ? (
                <p className="text-xs" style={{ color: "var(--text-muted)" }}>
                  {isEn ? "No items in review queue." : "İncelenecek kayıt yok."}
                </p>
              ) : (
                <div className="overflow-x-auto">
                  <table className="min-w-full text-xs border-collapse">
                    <thead>
                      <tr className="border-b" style={{ borderColor: "var(--border-strong)", color: "var(--text-muted)" }}>
                        <th className="py-2 pr-3 text-left font-medium">{isEn ? "Subject" : "Ders"}</th>
                        <th className="py-2 pr-3 text-left font-medium">{isEn ? "Status" : "Durum"}</th>
                        <th className="py-2 pr-3 text-left font-medium">{isEn ? "Summary" : "Soru Özeti"}</th>
                        <th className="py-2 text-left font-medium">{isEn ? "Detail" : "Detay"}</th>
                      </tr>
                    </thead>
                    <tbody>
                      {data.review_queue.map((r) => (
                        <tr key={r.id} className="border-b align-top" style={{ borderColor: "var(--border)" }}>
                          <td className="py-2.5 pr-3 whitespace-nowrap">{subjectLabel(r.subject, locale)}</td>
                          <td className="py-2.5 pr-3 whitespace-nowrap font-medium">
                            {r.verification_status}
                            {r.has_unreadable ? (isEn ? " (unreadable)" : " (okunamadı)") : ""}
                          </td>
                          <td className="py-2.5 pr-3 max-w-xs" style={{ color: "var(--text-secondary)" }}>
                            {r.question_text}
                          </td>
                          <td className="py-2.5" style={{ color: "var(--text-muted)" }}>
                            {r.verification_detail}
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              )}
            </section>

            <section className="card p-5 space-y-3">
              <h2 className="text-sm font-semibold">
                {isEn
                  ? "Recent User Feedback (PII-redacted)"
                  : "Son Kullanıcı Geri Bildirimleri (Kişisel veriler maskelenmiş)"}
              </h2>
              {data.recent_feedback.length === 0 ? (
                <p className="text-xs" style={{ color: "var(--text-muted)" }}>
                  {isEn ? "No feedback submitted yet." : "Henüz kullanıcı geri bildirimi yok."}
                </p>
              ) : (
                <div className="overflow-x-auto">
                  <table className="min-w-full text-xs border-collapse">
                    <thead>
                      <tr className="border-b" style={{ borderColor: "var(--border-strong)", color: "var(--text-muted)" }}>
                        <th className="py-2 pr-3 text-left font-medium">{isEn ? "Rating" : "Değerlendirme"}</th>
                        <th className="py-2 pr-3 text-left font-medium">{isEn ? "Category" : "Kategori"}</th>
                        <th className="py-2 pr-3 text-left font-medium">{isEn ? "Comment" : "Yorum"}</th>
                        <th className="py-2 text-left font-medium">{isEn ? "Solution" : "Çözüm No"}</th>
                      </tr>
                    </thead>
                    <tbody>
                      {data.recent_feedback.map((f) => (
                        <tr key={f.id} className="border-b align-top" style={{ borderColor: "var(--border)" }}>
                          <td className="py-2.5 pr-3 whitespace-nowrap font-medium" style={{ color: f.rating === "up" ? "var(--ok)" : "var(--bad)" }}>
                            {f.rating === "up" ? (isEn ? "Helpful" : "Faydalı") : isEn ? "Issue" : "Sorunlu"}
                          </td>
                          <td className="py-2.5 pr-3 whitespace-nowrap" style={{ color: "var(--text-secondary)" }}>
                            {f.category || "—"}
                          </td>
                          <td className="py-2.5 pr-3 max-w-md" style={{ color: "var(--text-secondary)" }}>
                            {f.comment || "—"}
                          </td>
                          <td className="py-2.5 font-mono-num whitespace-nowrap" style={{ color: "var(--text-muted)" }}>
                            {f.solution_id.slice(0, 8)}
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              )}
            </section>
          </div>
        )}
      </main>
    </div>
  );
}
