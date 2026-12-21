"use client";

import { useState } from "react";
import { useTranslations } from "next-intl";

export function FeedbackBar({ solutionId }: { solutionId: string }) {
  const t = useTranslations("feedback");
  const [done, setDone] = useState(false);
  const [reporting, setReporting] = useState(false);
  const [comment, setComment] = useState("");
  const [category, setCategory] = useState("wrong_answer");

  const send = async (rating: "up" | "down", report?: { category: string; comment: string }) => {
    try {
      await fetch(`/api/solutions/${solutionId}/feedback`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ rating, ...(report || {}) }),
      });
    } finally {
      setDone(true);
      setReporting(false);
    }
  };

  if (done) {
    return (
      <div className="card p-3 text-sm text-center" style={{ color: "var(--ok)" }}>
        {t("thanks")}
      </div>
    );
  }

  return (
    <div className="card p-4 space-y-3 no-print">
      <div className="flex flex-wrap items-center justify-between gap-2 text-sm">
        <span className="font-medium">{t("prompt")}</span>
        <div className="flex gap-2">
          <button type="button" className="btn-secondary text-xs" onClick={() => send("up")}>
            👍 {t("yes")}
          </button>
          <button type="button" className="btn-secondary text-xs" onClick={() => setReporting(true)}>
            👎 {t("no")} / {t("report")}
          </button>
        </div>
      </div>
      {reporting && (
        <div className="flex flex-col sm:flex-row gap-2 text-xs">
          <select
            value={category}
            onChange={(e) => setCategory(e.target.value)}
            className="rounded border px-2 py-1.5 bg-transparent"
            style={{ borderColor: "var(--border)" }}
          >
            <option value="wrong_answer">Yanlış cevap</option>
            <option value="wrong_ocr">Yanlış okuma</option>
            <option value="visual_error">Görsel hatası</option>
            <option value="unclear_steps">Belirsiz adım</option>
            <option value="other">Diğer</option>
          </select>
          <input
            type="text"
            value={comment}
            onChange={(e) => setComment(e.target.value)}
            placeholder="Kısa açıklama (opsiyonel)"
            className="flex-1 rounded border px-2 py-1.5 bg-transparent"
            style={{ borderColor: "var(--border)" }}
          />
          <button type="button" className="btn-primary text-xs" onClick={() => send("down", { category, comment })}>
            Gönder
          </button>
        </div>
      )}
    </div>
  );
}
