"use client";

import { memo } from "react";
import { useTranslations } from "next-intl";
import type { ExtractedQuestion } from "@/lib/schemas";

const DOT_COLOR = {
  math: "#1e4b8c",
  physics: "#157347",
  chemistry: "#8a5a00",
  biology: "#0f766e",
  turkish: "#9a3412",
  history: "#7c2d12",
  geography: "#0369a1",
  philosophy: "#6d28d9",
  english: "#4338ca",
  other: "#52525b",
} as const;

const EXAMPLES: Array<{
  key: string;
  subject: keyof typeof DOT_COLOR;
  title: string;
  latex: string;
  plain: string;
  visual_data?: ExtractedQuestion["visual_data"];
}> = [
  {
    key: "quad",
    subject: "math",
    title: "Matematik · Denklem",
    latex: "$x^2 - 5x + 6 = 0$ denkleminin köklerini bulunuz.",
    plain: "x^2 - 5x + 6 = 0 denkleminin köklerini bulunuz.",
  },
  {
    key: "kinematics",
    subject: "physics",
    title: "Fizik · Kinematik",
    latex: "$72$ km/h sabit hızla giden bir araç $5$ saniyede kaç metre yol alır?",
    plain: "72 km/h sabit hızla giden bir araç 5 saniyede kaç metre yol alır?",
  },
  {
    key: "balance",
    subject: "chemistry",
    title: "Kimya · Denkleştirme",
    latex: "$\\text{C}_3\\text{H}_8 + \\text{O}_2 \\rightarrow \\text{CO}_2 + \\text{H}_2\\text{O}$ tepkimesini denkleştiriniz.",
    plain: "C3H8 + O2 -> CO2 + H2O tepkimesini denkleştiriniz.",
  },
  {
    key: "biology",
    subject: "biology",
    title: "Biyoloji · Kalıtım",
    latex: "Heterozigot ($Aa$) iki bireyin çaprazlanması sonucu homozigot çekinik ($aa$) birey oluşma olasılığı yüzde kaçtır?",
    plain: "Heterozigot (Aa) iki bireyin çaprazlanması sonucu homozigot çekinik (aa) birey oluşma olasılığı yüzde kaçtır?",
  },
  {
    key: "turkish",
    subject: "turkish",
    title: "Türkçe · Anlam ve Yorum",
    latex: "\"Kitap okumak yalnızca bilgi biriktirmek değildir; insanın kendi dışındaki dünyalara açılan en güvenilir penceresidir.\" Bu cümleden aşağıdakilerden hangisi çıkarılamaz?",
    plain: "\"Kitap okumak yalnızca bilgi biriktirmek değildir; insanın kendi dışındaki dünyalara açılan en güvenilir penceresidir.\" Bu cümleden hangisi çıkarılamaz?",
  },
  {
    key: "circuit",
    subject: "physics",
    title: "Fizik · DC Devre",
    latex: "$12$ V kaynak, seri bağlı $R_1 = 4\\,\\Omega$ ve $R_2 = 2\\,\\Omega$ devresinde akımı bulunuz.",
    plain: "12 V kaynak, seri bağlı R1=4 ohm ve R2=2 ohm devresinde akımı bulunuz.",
    visual_data: {
      visual_type: "circuit",
      seen_summary: "12 V kaynak ile seri bağlı 4 Ω ve 2 Ω dirençler.",
      axes: [], points_and_curves: [], vectors: [], geometry: [],
      circuit: [
        { id: "V1", kind: "voltage_source", label: "V1", value: 12, unit: "V", node_a: "n1", node_b: "0", confidence: 0.96 },
        { id: "R1", kind: "resistor", label: "R1", value: 4, unit: "ohm", node_a: "n1", node_b: "n2", confidence: 0.95 },
        { id: "R2", kind: "resistor", label: "R2", value: 2, unit: "ohm", node_a: "n2", node_b: "0", confidence: 0.95 },
      ],
      chemistry_structures: [], tables: [], unreadable: [], conflicts: [], confidence: 0.95,
    },
  },
];

export const ExampleGallery = memo(function ExampleGallery({ onPick }: { onPick: (q: ExtractedQuestion) => void }) {
  const t = useTranslations("examples");
  return (
    <section className="space-y-3" aria-label={t("title")}>
      <div className="flex items-baseline justify-between gap-2">
        <h2 className="text-sm font-medium">{t("title")}</h2>
        <p className="text-xs hidden sm:block" style={{ color: "var(--text-muted)" }}>
          {t("subtitle")}
        </p>
      </div>
      <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-3">
        {EXAMPLES.map((ex) => (
          <button
            key={ex.key}
            type="button"
            data-testid={`example-${ex.key}`}
            onClick={() =>
              onPick({
                id: `ex-${ex.key}`,
                latex: ex.latex,
                plain_text: ex.plain,
                subject: ex.subject,
                topic: ex.title,
                difficulty: "easy",
                confidence: ex.visual_data?.visual_type === "unknown" ? 0.62 : 0.96,
                warnings: [],
                parts: [],
                choices: [],
                visual_data: ex.visual_data ?? null,
              })
            }
            className="card p-4 text-left hover:border-[var(--border-strong)] hover:bg-[var(--surface-muted)]/40 transition-colors space-y-2"
          >
            <div className="flex items-center gap-2 text-xs font-medium" style={{ color: "var(--text-muted)" }}>
              <span
                aria-hidden="true"
                className="h-2 w-2 rounded-full shrink-0"
                style={{ backgroundColor: DOT_COLOR[ex.subject] }}
              />
              <span>{ex.title}</span>
            </div>
            <div className="text-sm leading-snug line-clamp-2" style={{ color: "var(--text)" }}>
              {ex.plain}
            </div>
          </button>
        ))}
      </div>
    </section>
  );
});
