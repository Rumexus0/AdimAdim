"use client";

import { useState } from "react";
import { useLocale, useTranslations } from "next-intl";
import {
  AlertTriangle,
  Axis3d,
  CircuitBoard,
  Compass,
  FlaskConical,
  GitBranch,
  MoveUpRight,
  Plus,
  Ruler,
  Table2,
  Trash2,
} from "lucide-react";
import { confidenceLevel } from "@/lib/format";
import { circuitKindLabel, geomKindLabel, visualTypeLabel, type Locale } from "@/lib/labels";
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
    <span
      className="font-mono-num inline-flex items-center rounded-md px-2 py-0.5 text-xs font-medium shrink-0"
      style={{ backgroundColor: bg, color: fg }}
    >
      %{Math.round(score * 100)}
    </span>
  );
}

export function VisualDataPanel({ visualData, onChange }: VisualDataPanelProps) {
  const t = useTranslations("review");
  const locale = (useLocale() === "en" ? "en" : "tr") as Locale;

  const tabs: Array<{ id: string; label: string; count: number; Icon: typeof Compass }> = [
    { id: "axes", label: locale === "en" ? "Axes" : "Eksenler", count: visualData.axes.length, Icon: Axis3d },
    { id: "points", label: locale === "en" ? "Points & curves" : "Noktalar ve eğriler", count: visualData.points_and_curves.length, Icon: GitBranch },
    { id: "vectors", label: locale === "en" ? "Vectors" : "Vektörler", count: visualData.vectors.length, Icon: MoveUpRight },
    { id: "geometry", label: locale === "en" ? "Geometry" : "Geometri", count: visualData.geometry.length, Icon: Compass },
    { id: "circuit", label: locale === "en" ? "Circuit" : "Devre", count: visualData.circuit.length, Icon: CircuitBoard },
    { id: "chem", label: locale === "en" ? "Chemistry" : "Kimya", count: visualData.chemistry_structures.length, Icon: FlaskConical },
    { id: "tables", label: locale === "en" ? "Tables" : "Tablo", count: visualData.tables.length, Icon: Table2 },
  ].filter((x) => x.count > 0);

  const [active, setActive] = useState(tabs[0]?.id || "geometry");

  const addGeometry = () => {
    const id = `g_${Date.now()}`;
    onChange({
      ...visualData,
      geometry: [
        ...visualData.geometry,
        { id, kind: "length", label: "AB", value: null, unit: "", refs: [], confidence: 1.0 },
      ],
    });
    setActive("geometry");
  };

  return (
    <section className="card p-5 space-y-4" data-testid="visual-data-panel">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div className="flex flex-wrap items-center gap-2.5">
          <h3 className="font-medium text-sm">{t("visualTitle")}</h3>
          <span
            className="inline-flex items-center gap-1.5 rounded-md px-2 py-0.5 text-xs border"
            style={{ backgroundColor: "var(--surface-muted)", borderColor: "var(--border)", color: "var(--text-secondary)" }}
          >
            {visualTypeLabel(visualData.visual_type, locale)}
          </span>
        </div>
        <div className="flex items-center gap-2">
          <ConfPill score={visualData.confidence} />
          {tabs.length > 0 && active === "geometry" && (
            <button type="button" className="btn-ghost text-xs py-1 px-2" onClick={addGeometry}>
              <Plus className="h-3.5 w-3.5" strokeWidth={1.6} />
              {locale === "en" ? "Add item" : "Öğe ekle"}
            </button>
          )}
        </div>
      </div>

      {visualData.seen_summary && (
        <p className="text-xs leading-relaxed" style={{ color: "var(--text-secondary)" }}>
          {visualData.seen_summary}
        </p>
      )}

      {visualData.scale_reliable === false && (
        <div
          className="flex items-start gap-2.5 rounded-lg p-3 text-xs leading-relaxed border"
          style={{ backgroundColor: "var(--warn-soft)", color: "var(--warn)", borderColor: "color-mix(in srgb, var(--warn) 25%, transparent)" }}
        >
          <Ruler className="h-4 w-4 shrink-0 mt-0.5" strokeWidth={1.6} />
          <span>{t("notToScale")}</span>
        </div>
      )}

      {visualData.conflicts.length > 0 && (
        <div
          className="rounded-lg p-3 text-xs space-y-1 border"
          style={{ backgroundColor: "var(--warn-soft)", color: "var(--text)", borderColor: "color-mix(in srgb, var(--warn) 25%, transparent)" }}
        >
          <div className="flex items-center gap-1.5 font-medium" style={{ color: "var(--warn)" }}>
            <AlertTriangle className="h-3.5 w-3.5" strokeWidth={1.6} />
            {t("conflictTitle")}
          </div>
          {visualData.conflicts.map((c, i) => (
            <p key={i} style={{ color: "var(--text-secondary)" }}>
              {c.description} — {locale === "en" ? "Text" : "Metin"}: <strong className="text-[var(--text)]">{c.text_says}</strong>,{" "}
              {locale === "en" ? "Image" : "Görsel"}: <strong className="text-[var(--text)]">{c.image_says}</strong> ({c.chosen}). {c.reason}
            </p>
          ))}
        </div>
      )}

      {visualData.unreadable.length > 0 && (
        <div
          className="rounded-lg p-3.5 text-xs space-y-2.5 border"
          style={{ backgroundColor: "var(--bad-soft)", color: "var(--text)", borderColor: "color-mix(in srgb, var(--bad) 25%, transparent)" }}
        >
          <div className="font-medium" style={{ color: "var(--bad)" }}>
            {t("unreadableTitle")}
          </div>
          <p style={{ color: "var(--text-secondary)" }}>{t("unreadableHint")}</p>
          {visualData.unreadable.map((u, idx) => (
            <div key={u.id} className="flex flex-col sm:flex-row sm:items-center gap-2">
              <label className="min-w-40 font-medium" htmlFor={`unr-${u.id}`}>
                {u.description} {u.location_hint ? `(${u.location_hint})` : ""}
              </label>
              <input
                id={`unr-${u.id}`}
                type="text"
                value={u.user_value || ""}
                placeholder={locale === "en" ? "Enter value (optional)" : "Değer girin (isteğe bağlı)"}
                onChange={(e) => {
                  const next = [...visualData.unreadable];
                  next[idx] = { ...u, user_value: e.target.value };
                  onChange({ ...visualData, unreadable: next });
                }}
                className="input-field flex-1 px-2.5 py-1.5 text-xs"
              />
            </div>
          ))}
        </div>
      )}

      {tabs.length > 0 && (
        <>
          <div className="flex flex-wrap gap-1.5 border-b pb-3" style={{ borderColor: "var(--border)" }}>
            {tabs.map((tab) => {
              const isActive = active === tab.id;
              return (
                <button
                  key={tab.id}
                  type="button"
                  onClick={() => setActive(tab.id)}
                  className="inline-flex items-center gap-1.5 rounded-lg px-2.5 py-1.5 text-xs font-medium border transition-colors"
                  style={{
                    borderColor: isActive ? "var(--accent)" : "transparent",
                    backgroundColor: isActive ? "var(--accent-soft)" : "var(--surface-muted)",
                    color: isActive ? "var(--accent)" : "var(--text-secondary)",
                  }}
                >
                  <tab.Icon className="h-3.5 w-3.5" strokeWidth={1.5} />
                  <span>{tab.label}</span>
                  <span className="font-mono-num opacity-70">{tab.count}</span>
                </button>
              );
            })}
          </div>

          <div className="space-y-2 text-xs">
            {active === "axes" &&
              visualData.axes.map((ax, i) => (
                <div
                  key={ax.id || i}
                  className="flex flex-wrap items-center gap-2 rounded-lg border px-3 py-2"
                  style={{ borderColor: "var(--border)", backgroundColor: "var(--surface)" }}
                >
                  <span className="font-mono-num font-semibold uppercase w-5">{ax.name}</span>
                  <input
                    value={ax.label}
                    onChange={(e) => {
                      const next = [...visualData.axes];
                      next[i] = { ...ax, label: e.target.value };
                      onChange({ ...visualData, axes: next });
                    }}
                    className="input-field px-2 py-1 text-xs w-32"
                    aria-label={`${ax.name} label`}
                  />
                  <input
                    value={ax.unit || ""}
                    placeholder={locale === "en" ? "unit" : "birim"}
                    onChange={(e) => {
                      const next = [...visualData.axes];
                      next[i] = { ...ax, unit: e.target.value || null };
                      onChange({ ...visualData, axes: next });
                    }}
                    className="input-field px-2 py-1 text-xs w-20"
                    aria-label={`${ax.name} unit`}
                  />
                  <span style={{ color: "var(--text-muted)" }}>{ax.scale === "log" ? "log" : "lineer"}</span>
                  {ax.calibration && (
                    <span className="font-mono-num text-[11px]" style={{ color: "var(--ok)" }}>
                      OpenCV ±%{ax.calibration.error_pct}
                    </span>
                  )}
                  <span className="ml-auto">
                    <ConfPill score={ax.confidence} />
                  </span>
                </div>
              ))}

            {active === "circuit" &&
              visualData.circuit.map((el, i) => (
                <div
                  key={el.id || i}
                  className="flex flex-wrap items-center gap-2 rounded-lg border px-3 py-2"
                  style={{ borderColor: "var(--border)" }}
                >
                  <span className="font-medium w-28 truncate" style={{ color: "var(--text-secondary)" }}>
                    {circuitKindLabel(el.kind, locale)}
                  </span>
                  <span className="font-mono-num font-semibold">{el.label}</span>
                  <span className="font-mono-num" style={{ color: "var(--text-muted)" }}>
                    {el.node_a} → {el.node_b}
                  </span>
                  <input
                    type="number"
                    value={el.value ?? ""}
                    onChange={(e) => {
                      const next = [...visualData.circuit];
                      next[i] = { ...el, value: e.target.value === "" ? null : Number(e.target.value) };
                      onChange({ ...visualData, circuit: next });
                    }}
                    className="input-field font-mono-num px-2 py-1 text-xs w-20"
                    aria-label={`${el.label} value`}
                  />
                  <span style={{ color: "var(--text-secondary)" }}>{el.unit}</span>
                  <span className="ml-auto">
                    <ConfPill score={el.confidence} />
                  </span>
                </div>
              ))}

            {active === "vectors" &&
              visualData.vectors.map((v, i) => (
                <div
                  key={v.id || i}
                  className="flex flex-wrap items-center gap-2 rounded-lg border px-3 py-2"
                  style={{ borderColor: "var(--border)" }}
                >
                  <span className="font-semibold w-14">{v.label}</span>
                  <input
                    type="number"
                    value={v.magnitude ?? ""}
                    placeholder="|"
                    onChange={(e) => {
                      const next = [...visualData.vectors];
                      next[i] = { ...v, magnitude: e.target.value === "" ? null : Number(e.target.value) };
                      onChange({ ...visualData, vectors: next });
                    }}
                    className="input-field font-mono-num px-2 py-1 text-xs w-20"
                  />
                  <span style={{ color: "var(--text-secondary)" }}>{v.unit}</span>
                  <span className="font-mono-num" style={{ color: "var(--text-muted)" }}>
                    {v.direction_deg ?? "?"}°
                  </span>
                  <span className="ml-auto">
                    <ConfPill score={v.confidence} />
                  </span>
                </div>
              ))}

            {active === "geometry" && (
              <div className="grid grid-cols-1 sm:grid-cols-2 gap-2">
                {visualData.geometry.map((g, i) => (
                  <div
                    key={g.id || i}
                    className="flex items-center gap-2 rounded-lg border px-3 py-2"
                    style={{ borderColor: "var(--border)" }}
                  >
                    <span className="text-[11px] font-medium shrink-0 w-16" style={{ color: "var(--text-muted)" }}>
                      {geomKindLabel(g.kind, locale)}
                    </span>
                    <input
                      value={g.label}
                      onChange={(e) => {
                        const next = [...visualData.geometry];
                        next[i] = { ...g, label: e.target.value };
                        onChange({ ...visualData, geometry: next });
                      }}
                      className="input-field px-2 py-1 text-xs min-w-0 flex-1"
                      aria-label={g.label}
                    />
                    {g.value !== null && g.value !== undefined && (
                      <input
                        type="number"
                        value={g.value}
                        onChange={(e) => {
                          const next = [...visualData.geometry];
                          next[i] = { ...g, value: e.target.value === "" ? null : Number(e.target.value) };
                          onChange({ ...visualData, geometry: next });
                        }}
                        className="input-field font-mono-num px-2 py-1 text-xs w-16"
                      />
                    )}
                    <ConfPill score={g.confidence} />
                    <button
                      type="button"
                      aria-label={locale === "en" ? "Remove" : "Sil"}
                      onClick={() => {
                        const next = visualData.geometry.filter((_, idx) => idx !== i);
                        onChange({ ...visualData, geometry: next });
                      }}
                      className="p-1 rounded hover:bg-[var(--surface-muted)]"
                      style={{ color: "var(--text-muted)" }}
                    >
                      <Trash2 className="h-3.5 w-3.5" strokeWidth={1.5} />
                    </button>
                  </div>
                ))}
              </div>
            )}

            {active === "points" &&
              visualData.points_and_curves.map((p, i) => (
                <div
                  key={p.id || i}
                  className="flex flex-wrap items-center gap-2.5 rounded-lg border px-3 py-2"
                  style={{ borderColor: "var(--border)" }}
                >
                  <span className="font-semibold">{p.label || p.kind}</span>
                  <span className="font-mono-num" style={{ color: "var(--text-secondary)" }}>
                    ({p.x ?? "?"}{p.uncertainty_x ? ` ± ${p.uncertainty_x}` : ""}, {p.y ?? "?"}{p.uncertainty_y ? ` ± ${p.uncertainty_y}` : ""})
                  </span>
                  {p.equation_guess && (
                    <code className="font-mono-num rounded px-1.5 py-0.5 text-[11px]" style={{ backgroundColor: "var(--surface-muted)" }}>
                      {p.equation_guess}
                    </code>
                  )}
                  <span className="ml-auto">
                    <ConfPill score={p.confidence} />
                  </span>
                </div>
              ))}

            {active === "chem" &&
              visualData.chemistry_structures.map((c, i) => (
                <div
                  key={c.id || i}
                  className="flex flex-wrap items-center gap-2.5 rounded-lg border px-3 py-2"
                  style={{ borderColor: "var(--border)" }}
                >
                  <span className="font-semibold">{c.name || (locale === "en" ? "Structure" : "Yapı")}</span>
                  {c.smiles && (
                    <code className="font-mono-num rounded px-1.5 py-0.5 text-[11px]" style={{ backgroundColor: "var(--surface-muted)" }}>
                      {c.smiles}
                    </code>
                  )}
                  {c.rdkit?.valid && (
                    <span className="font-mono-num text-[11px]" style={{ color: "var(--ok)" }}>
                      RDKit: {c.rdkit.formula} · {c.rdkit.mol_weight} g/mol
                    </span>
                  )}
                  <span className="ml-auto">
                    <ConfPill score={c.confidence} />
                  </span>
                </div>
              ))}

            {active === "tables" &&
              visualData.tables.map((tb, i) => (
                <div key={tb.id || i} className="overflow-x-auto rounded-lg border" style={{ borderColor: "var(--border)" }}>
                  {tb.title && <div className="font-medium px-3 py-2 border-b" style={{ borderColor: "var(--border)", backgroundColor: "var(--surface-muted)" }}>{tb.title}</div>}
                  <table className="min-w-full text-xs">
                    <thead>
                      <tr style={{ backgroundColor: "var(--surface-muted)" }}>
                        {tb.headers.map((h, hi) => (
                          <th key={hi} className="px-3 py-2 text-left font-medium border-b" style={{ borderColor: "var(--border)" }}>{h}</th>
                        ))}
                      </tr>
                    </thead>
                    <tbody>
                      {tb.rows.map((row, ri) => (
                        <tr key={ri} className="border-t" style={{ borderColor: "var(--border)" }}>
                          {row.map((cell, ci) => (
                            <td key={ci} className="px-3 py-2 font-mono-num">{cell}</td>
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
    </section>
  );
}
