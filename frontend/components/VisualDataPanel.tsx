"use client";

import { useState } from "react";
import { useTranslations } from "next-intl";
import { confidenceLevel } from "@/lib/format";
import type { VisualData } from "@/lib/schemas";

interface VisualDataPanelProps {
  visualData: VisualData;
  onChange: (next: VisualData) => void;
}

function ConfPill({ score }: { score: number }) {
  const lvl = confidenceLevel(score);
  const bg = lvl === "high" ? "var(--ok-soft)" : lvl === "medium" ? "var(--warn-soft)" : "var(--bad-soft)";
  const fg = lvl === "high" ? "var(--ok)" : lvl === "medium" ? "var(--warn)" : "var(--bad)";
  return (
    <span className="rounded-full px-2 py-0.5 text-xs font-semibold" style={{ backgroundColor: bg, color: fg }}>
      {Math.round(score * 100)}%
    </span>
  );
}

export function VisualDataPanel({ visualData, onChange }: VisualDataPanelProps) {
  const t = useTranslations("review");
  const tabs: Array<{ id: string; label: string; count: number }> = [
    { id: "axes", label: "Eksenler", count: visualData.axes.length },
    { id: "points", label: "Noktalar/Eğriler", count: visualData.points_and_curves.length },
    { id: "vectors", label: "Vektörler", count: visualData.vectors.length },
    { id: "geometry", label: "Geometri", count: visualData.geometry.length },
    { id: "circuit", label: "Devre", count: visualData.circuit.length },
    { id: "chem", label: "Kimya", count: visualData.chemistry_structures.length },
    { id: "tables", label: "Tablo", count: visualData.tables.length },
  ].filter((x) => x.count > 0);

  const [active, setActive] = useState(tabs[0]?.id || "axes");

  return (
    <div className="card p-4 space-y-3" data-testid="visual-data-panel">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div className="flex items-center gap-2">
          <h3 className="font-semibold text-sm">{t("visualTitle")}</h3>
          <span className="rounded px-2 py-0.5 text-xs" style={{ backgroundColor: "var(--surface-muted)" }}>
            {visualData.visual_type}
          </span>
        </div>
        <ConfPill score={visualData.confidence} />
      </div>

      {visualData.scale_reliable === false && (
        <div className="rounded-lg p-2.5 text-xs font-medium" style={{ backgroundColor: "var(--warn-soft)", color: "var(--warn)" }}>
          {t("notToScale")}
        </div>
      )}

      {visualData.conflicts.length > 0 && (
        <div className="rounded-lg p-3 text-xs space-y-1" style={{ backgroundColor: "var(--warn-soft)", color: "var(--text)" }}>
          <div className="font-bold">{t("conflictTitle")}</div>
          {visualData.conflicts.map((c, i) => (
            <p key={i}>
              {c.description} — Metin: <strong>{c.text_says}</strong>, Görsel: <strong>{c.image_says}</strong> (esas: {c.chosen}). {c.reason}
            </p>
          ))}
        </div>
      )}

      {visualData.unreadable.length > 0 && (
        <div className="rounded-lg p-3 text-xs space-y-2" style={{ backgroundColor: "var(--bad-soft)", color: "var(--text)" }}>
          <div className="font-bold">{t("unreadableTitle")}</div>
          <p>{t("unreadableHint")}</p>
          {visualData.unreadable.map((u, idx) => (
            <div key={u.id} className="flex flex-col sm:flex-row sm:items-center gap-2">
              <label className="min-w-40 font-medium" htmlFor={`unr-${u.id}`}>
                {u.description} {u.location_hint ? `(${u.location_hint})` : ""}
              </label>
              <input
                id={`unr-${u.id}`}
                type="text"
                value={u.user_value || ""}
                placeholder="Değer girin (opsiyonel)"
                onChange={(e) => {
                  const next = [...visualData.unreadable];
                  next[idx] = { ...u, user_value: e.target.value };
                  onChange({ ...visualData, unreadable: next });
                }}
                className="flex-1 rounded border px-2 py-1 bg-white dark:bg-slate-900"
                style={{ borderColor: "var(--border)" }}
              />
            </div>
          ))}
        </div>
      )}

      {tabs.length > 0 && (
        <>
          <div className="flex flex-wrap gap-1.5 border-b pb-2" style={{ borderColor: "var(--border)" }}>
            {tabs.map((tab) => (
              <button
                key={tab.id}
                type="button"
                onClick={() => setActive(tab.id)}
                className="rounded-md px-2.5 py-1 text-xs font-medium"
                style={{
                  backgroundColor: active === tab.id ? "var(--accent-soft)" : "var(--surface-muted)",
                  color: active === tab.id ? "var(--accent)" : "var(--text-muted)",
                }}
              >
                {tab.label} ({tab.count})
              </button>
            ))}
          </div>

          <div className="space-y-2 text-xs">
            {active === "axes" &&
              visualData.axes.map((ax, i) => (
                <div key={ax.id || i} className="flex flex-wrap items-center gap-2 rounded border p-2" style={{ borderColor: "var(--border)" }}>
                  <span className="font-bold uppercase">{ax.name}</span>
                  <input
                    value={ax.label}
                    onChange={(e) => {
                      const next = [...visualData.axes];
                      next[i] = { ...ax, label: e.target.value };
                      onChange({ ...visualData, axes: next });
                    }}
                    className="rounded border px-2 py-0.5 bg-transparent w-28"
                    style={{ borderColor: "var(--border)" }}
                    aria-label={`${ax.name} label`}
                  />
                  <input
                    value={ax.unit || ""}
                    placeholder="birim"
                    onChange={(e) => {
                      const next = [...visualData.axes];
                      next[i] = { ...ax, unit: e.target.value || null };
                      onChange({ ...visualData, axes: next });
                    }}
                    className="rounded border px-2 py-0.5 bg-transparent w-20"
                    style={{ borderColor: "var(--border)" }}
                    aria-label={`${ax.name} unit`}
                  />
                  <span style={{ color: "var(--text-muted)" }}>{ax.scale}</span>
                  {ax.calibration && (
                    <span className="text-[11px]" style={{ color: "var(--ok)" }}>
                      OpenCV kalib. hata %{ax.calibration.error_pct}
                    </span>
                  )}
                  <ConfPill score={ax.confidence} />
                </div>
              ))}

            {active === "circuit" &&
              visualData.circuit.map((el, i) => (
                <div key={el.id || i} className="flex flex-wrap items-center gap-2 rounded border p-2" style={{ borderColor: "var(--border)" }}>
                  <span className="font-bold">{el.label || el.kind}</span>
                  <span style={{ color: "var(--text-muted)" }}>{el.node_a} → {el.node_b}</span>
                  <input
                    type="number"
                    value={el.value ?? ""}
                    onChange={(e) => {
                      const next = [...visualData.circuit];
                      next[i] = { ...el, value: e.target.value === "" ? null : Number(e.target.value) };
                      onChange({ ...visualData, circuit: next });
                    }}
                    className="rounded border px-2 py-0.5 bg-transparent w-20"
                    style={{ borderColor: "var(--border)" }}
                    aria-label={`${el.label} value`}
                  />
                  <span>{el.unit}</span>
                  <ConfPill score={el.confidence} />
                </div>
              ))}

            {active === "vectors" &&
              visualData.vectors.map((v, i) => (
                <div key={v.id || i} className="flex flex-wrap items-center gap-2 rounded border p-2" style={{ borderColor: "var(--border)" }}>
                  <span className="font-bold">{v.label}</span>
                  <span>{v.magnitude ?? "?"} {v.unit}</span>
                  <span>{v.direction_deg ?? "?"}°</span>
                  <ConfPill score={v.confidence} />
                </div>
              ))}

            {active === "geometry" &&
              visualData.geometry.map((g, i) => (
                <div key={g.id || i} className="flex flex-wrap items-center gap-2 rounded border p-2" style={{ borderColor: "var(--border)" }}>
                  <span className="font-bold">{g.kind}</span>
                  <span>{g.label}</span>
                  {g.value !== null && g.value !== undefined && <span>{g.value} {g.unit}</span>}
                  <ConfPill score={g.confidence} />
                </div>
              ))}

            {active === "points" &&
              visualData.points_and_curves.map((p, i) => (
                <div key={p.id || i} className="flex flex-wrap items-center gap-2 rounded border p-2" style={{ borderColor: "var(--border)" }}>
                  <span className="font-bold">{p.label || p.kind}</span>
                  <span>({p.x ?? "?"}{p.uncertainty_x ? ` ± ${p.uncertainty_x}` : ""}, {p.y ?? "?"}{p.uncertainty_y ? ` ± ${p.uncertainty_y}` : ""})</span>
                  {p.equation_guess && <code>{p.equation_guess}</code>}
                  <ConfPill score={p.confidence} />
                </div>
              ))}

            {active === "chem" &&
              visualData.chemistry_structures.map((c, i) => (
                <div key={c.id || i} className="flex flex-wrap items-center gap-2 rounded border p-2" style={{ borderColor: "var(--border)" }}>
                  <span className="font-bold">{c.name || "Yapı"}</span>
                  {c.smiles && <code>{c.smiles}</code>}
                  {c.rdkit?.valid && <span style={{ color: "var(--ok)" }}>RDKit: {c.rdkit.formula} ({c.rdkit.mol_weight} g/mol)</span>}
                  <ConfPill score={c.confidence} />
                </div>
              ))}

            {active === "tables" &&
              visualData.tables.map((tb, i) => (
                <div key={tb.id || i} className="overflow-x-auto">
                  {tb.title && <div className="font-semibold mb-1">{tb.title}</div>}
                  <table className="min-w-full border text-xs" style={{ borderColor: "var(--border)" }}>
                    <thead>
                      <tr>
                        {tb.headers.map((h, hi) => (
                          <th key={hi} className="border px-2 py-1 text-left" style={{ borderColor: "var(--border)" }}>{h}</th>
                        ))}
                      </tr>
                    </thead>
                    <tbody>
                      {tb.rows.map((row, ri) => (
                        <tr key={ri}>
                          {row.map((cell, ci) => (
                            <td key={ci} className="border px-2 py-1" style={{ borderColor: "var(--border)" }}>{cell}</td>
                          ))}
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              ))}
          </div>
        </>
      )}
    </div>
  );
}
