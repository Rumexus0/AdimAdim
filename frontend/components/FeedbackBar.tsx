"use client";

import { useState } from "react";
import { useTranslations } from "next-intl";
import { Check, ThumbsDown, ThumbsUp } from "lucide-react";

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
      <div className="card p-3.5 text-sm flex items-center justify-center gap-2" style={{ color: "var(--ok)" }}>
        <Check className="h-4 w-4" strokeWidth={1.7} />
        {t("thanks")}
      </div>
    );
  }

  return (
    <div className="card p-4 space-y-3 no-print">
      <div className="flex flex-wrap items-center justify-between gap-2 text-sm">
        <span style={{ color: "var(--text-secondary)" }}>{t("prompt")}</span>
        <div className="flex gap-2">
          <button type="button" className="btn-secondary text-xs py-2" onClick={() => send("up")}>
            <ThumbsUp className="h-3.5 w-3.5" strokeWidth={1.5} />
            {t("yes")}
          </button>
          <button type="button" className="btn-secondary text-xs py-2" onClick={() => setReporting(true)}>
            <ThumbsDown className="h-3.5 w-3.5" strokeWidth={1.5} />
            {t("no")} / {t("report")}
          </button>
        </div>
      </div>
      {reporting && (
        <div className="flex flex-col sm:flex-row gap-2 text-xs">
          <select
            value={category}
            onChange={(e) => setCategory(e.target.value)}
            className="input-field px-2.5 py-2"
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
            placeholder="Kısa açıklama (isteğe bağlı)"
            className="input-field flex-1 px-2.5 py-2"
          />
          <button type="button" className="btn-primary text-xs py-2" onClick={() => send("down", { category, comment })}>
            Gönder
          </button>
        </div>
      )}
    </div>
  );
}
