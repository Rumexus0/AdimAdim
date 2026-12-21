"use client";

import { useEffect, useState } from "react";
import Link from "next/link";
import { MathBlock } from "@/components/MathBlock";

interface HistoryItem {
  id: string;
  subject: string;
  topic: string;
  verification_status: string;
  latex: string;
  final_latex: string;
  created_at: string;
}

export default function HistoryPage() {
  const [items, setItems] = useState<HistoryItem[]>([]);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    fetch("/api/history")
      .then((r) => r.json())
      .then((d) => setItems(d.items || []))
      .finally(() => setLoading(false));
  }, []);

  return (
    <main className="mx-auto max-w-4xl p-4 sm:p-8 space-y-4">
      <div className="flex items-center justify-between">
        <h1 className="text-xl font-bold">Kaydedilen Çözümler</h1>
        <Link href="/" className="btn-secondary text-xs">
          ← Soru Çöz
        </Link>
      </div>
      {loading ? (
        <p className="text-sm">Yükleniyor...</p>
      ) : items.length === 0 ? (
        <div className="card p-6 text-sm" style={{ color: "var(--text-muted)" }}>
          Henüz kaydedilmiş çözüm yok. Giriş yapıp &ldquo;Çözümü geçmişime kaydet&rdquo; seçeneğini işaretleyebilirsin.
        </div>
      ) : (
        <div className="space-y-3">
          {items.map((it) => (
            <div key={it.id} className="card p-4 space-y-1.5">
              <div className="flex items-center justify-between text-xs" style={{ color: "var(--text-muted)" }}>
                <span>
                  {it.subject} · {it.topic} · <strong>{it.verification_status}</strong>
                </span>
                <Link href={`/solution/${it.id}/print`} className="underline" style={{ color: "var(--accent)" }}>
                  Yazdır / PDF
                </Link>
              </div>
              <MathBlock latex={it.latex} display={false} />
            </div>
          ))}
        </div>
      )}
    </main>
  );
}
