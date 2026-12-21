"use client";

import { useEffect, useState } from "react";
import Link from "next/link";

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
  recent_feedback: Array<{ id: number; solution_id: string; rating: string; category?: string; comment?: string }>;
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
  const [data, setData] = useState<AdminOverview | null>(null);
  const [err, setErr] = useState<string | null>(null);

  useEffect(() => {
    fetch("/api/admin")
      .then(async (r) => {
        if (!r.ok) {
          setErr(r.status === 403 ? "Bu sayfa yalnızca yönetici hesaplarına açıktır." : "Veriler yüklenemedi.");
          return;
        }
        setData(await r.json());
      })
      .catch(() => setErr("Bağlantı hatası."));
  }, []);

  return (
    <main className="mx-auto max-w-5xl p-4 sm:p-8 space-y-6">
      <div className="flex items-center justify-between">
        <h1 className="text-xl font-bold">Yönetim Paneli</h1>
        <Link href="/" className="btn-secondary text-xs">
          ← Ana Sayfa
        </Link>
      </div>

      {err && (
        <div className="card p-4 text-sm" style={{ backgroundColor: "var(--bad-soft)", color: "var(--bad)" }}>
          {err}
        </div>
      )}

      {data && (
        <>
          {data.budget.warning_active && (
            <div className="card p-3 text-sm font-semibold" style={{ backgroundColor: "var(--warn-soft)", color: "var(--warn)" }}>
              Günlük harcama uyarı eşiği aşıldı: ${data.budget.today_usd} / ${data.budget.daily_limit_usd}
            </div>
          )}

          <div className="grid grid-cols-2 md:grid-cols-4 gap-3 text-sm">
            <div className="card p-4"><div className="text-xs text-slate-500">Kayıtlı Kullanıcı</div><div className="text-2xl font-bold">{data.counts.registered_users ?? 0}</div></div>
            <div className="card p-4"><div className="text-xs text-slate-500">Toplam Çözüm</div><div className="text-2xl font-bold">{data.counts.total_solutions}</div></div>
            <div className="card p-4"><div className="text-xs text-slate-500">Başarısız İstek</div><div className="text-2xl font-bold">{data.counts.failed_requests}</div></div>
            <div className="card p-4"><div className="text-xs text-slate-500">Ortalama / p95 Süre</div><div className="text-lg font-bold">{data.latency.avg_ms} / {data.latency.p95_ms} ms</div></div>
            <div className="card p-4"><div className="text-xs text-slate-500">Bugünkü Maliyet</div><div className="text-xl font-bold">${data.budget.today_usd.toFixed(4)}</div></div>
            <div className="card p-4"><div className="text-xs text-slate-500">Toplam Maliyet</div><div className="text-xl font-bold">${data.budget.total_usd.toFixed(4)}</div></div>
            <div className="card p-4"><div className="text-xs text-slate-500">Beğeni / Beğenmeme</div><div className="text-xl font-bold">{data.counts.feedback_up} / {data.counts.feedback_down}</div></div>
          </div>

          <section className="card p-4 space-y-3">
            <h2 className="font-bold text-sm">İnceleme Kuyruğu (Doğrulanamayan / Başarısız / Okunamadı — görselsiz)</h2>
            {data.review_queue.length === 0 ? (
              <p className="text-xs" style={{ color: "var(--text-muted)" }}>İncelenecek kayıt yok.</p>
            ) : (
              <div className="overflow-x-auto">
                <table className="min-w-full text-xs border" style={{ borderColor: "var(--border)" }}>
                  <thead>
                    <tr>
                      <th className="border px-2 py-1 text-left">Konu</th>
                      <th className="border px-2 py-1 text-left">Durum</th>
                      <th className="border px-2 py-1 text-left">Soru Özeti</th>
                      <th className="border px-2 py-1 text-left">Detay</th>
                    </tr>
                  </thead>
                  <tbody>
                    {data.review_queue.map((r) => (
                      <tr key={r.id}>
                        <td className="border px-2 py-1">{r.subject}</td>
                        <td className="border px-2 py-1 font-semibold">
                          {r.verification_status} {r.has_unreadable ? "(okunamadı)" : ""}
                        </td>
                        <td className="border px-2 py-1">{r.question_text}</td>
                        <td className="border px-2 py-1">{r.verification_detail}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </section>
        </>
      )}
    </main>
  );
}
