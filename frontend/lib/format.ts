export function formatNumber(
  value: number,
  locale: "tr" | "en",
  opts: { decimals?: number | null; sigFigs?: number } = {}
): string {
  if (!Number.isFinite(value)) return String(value);
  const intlLocale = locale === "tr" ? "tr-TR" : "en-US";
  if (opts.decimals !== null && opts.decimals !== undefined) {
    return new Intl.NumberFormat(intlLocale, {
      minimumFractionDigits: opts.decimals,
      maximumFractionDigits: opts.decimals,
      useGrouping: false,
    }).format(value);
  }
  const sig = Math.max(1, Math.min(12, opts.sigFigs ?? 3));
  if (value !== 0 && (Math.abs(value) >= 1e6 || Math.abs(value) < 1e-4)) {
    const exp = value.toExponential(Math.max(0, sig - 1));
    return locale === "tr" ? exp.replace(".", ",") : exp;
  }
  return new Intl.NumberFormat(intlLocale, {
    maximumSignificantDigits: sig,
    useGrouping: false,
  }).format(value);
}

export function formatValueWithUnit(
  value: number | number[] | null | undefined,
  unit: string,
  locale: "tr" | "en",
  opts: { decimals?: number | null; sigFigs?: number } = {}
): string {
  if (value === null || value === undefined) return "";
  const formatted = Array.isArray(value)
    ? value.map((v) => formatNumber(v, locale, opts)).join(locale === "tr" ? "; " : ", ")
    : formatNumber(value, locale, opts);
  return unit ? `${formatted} ${unit}` : formatted;
}

export function confidenceLevel(score: number): "high" | "medium" | "low" {
  if (score >= 0.8) return "high";
  if (score >= 0.5) return "medium";
  return "low";
}
