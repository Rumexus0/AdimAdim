"use client";

import { useEffect, useState } from "react";
import { useTheme } from "next-themes";
import { useLocale, useTranslations } from "next-intl";
import { usePathname, useRouter } from "next/navigation";

interface SettingsMenuProps {
  decimals: number | null;
  onDecimalsChange: (val: number | null) => void;
}

export function SettingsMenu({ decimals, onDecimalsChange }: SettingsMenuProps) {
  const t = useTranslations("settings");
  const { theme, setTheme } = useTheme();
  const locale = useLocale();
  const pathname = usePathname();
  const router = useRouter();
  const [open, setOpen] = useState(false);
  const [mounted, setMounted] = useState(false);

  useEffect(() => {
    setMounted(true);
  }, []);

  const switchLocale = (target: "tr" | "en") => {
    if (target === locale) return;
    const stripped = pathname.replace(/^\/(tr|en)(?=\/|$)/, "") || "/";
    const nextPath = target === "tr" ? stripped : `/en${stripped === "/" ? "" : stripped}`;
    router.push(nextPath);
  };

  return (
    <div className="relative">
      <button
        type="button"
        className="btn-secondary text-sm"
        aria-expanded={open}
        aria-haspopup="menu"
        onClick={() => setOpen((o) => !o)}
      >
        ⚙
      </button>
      {open && (
        <div
          role="menu"
          className="card absolute right-0 mt-2 w-64 p-4 shadow-lg z-40 space-y-4 text-sm"
        >
          <div>
            <div className="font-semibold mb-1.5">{t("theme")}</div>
            <div className="grid grid-cols-3 gap-1.5">
              {(["light", "dark", "system"] as const).map((th) => (
                <button
                  key={th}
                  type="button"
                  onClick={() => setTheme(th)}
                  className={`rounded-md px-2 py-1 border text-xs ${
                    mounted && theme === th ? "font-bold" : ""
                  }`}
                  style={{
                    borderColor: mounted && theme === th ? "var(--accent)" : "var(--border)",
                    backgroundColor: mounted && theme === th ? "var(--accent-soft)" : "transparent",
                  }}
                >
                  {t(th)}
                </button>
              ))}
            </div>
          </div>

          <div>
            <div className="font-semibold mb-1.5">{t("language")}</div>
            <div className="grid grid-cols-2 gap-1.5">
              {(["tr", "en"] as const).map((lng) => (
                <button
                  key={lng}
                  type="button"
                  onClick={() => {
                    setOpen(false);
                    switchLocale(lng);
                  }}
                  className="rounded-md px-2 py-1 border text-xs"
                  style={{
                    borderColor: locale === lng ? "var(--accent)" : "var(--border)",
                    backgroundColor: locale === lng ? "var(--accent-soft)" : "transparent",
                  }}
                >
                  {lng === "tr" ? "Türkçe" : "English"}
                </button>
              ))}
            </div>
          </div>

          <div>
            <label htmlFor="decimals-select" className="font-semibold block mb-1.5">
              {t("decimals")}
            </label>
            <select
              id="decimals-select"
              value={decimals === null ? "auto" : String(decimals)}
              onChange={(e) => onDecimalsChange(e.target.value === "auto" ? null : Number(e.target.value))}
              className="w-full rounded-md border px-2 py-1.5 bg-transparent"
              style={{ borderColor: "var(--border)" }}
            >
              <option value="auto">{t("sigFigs")}</option>
              {[0, 1, 2, 3, 4, 5].map((n) => (
                <option key={n} value={n}>
                  {n}
                </option>
              ))}
            </select>
          </div>
        </div>
      )}
    </div>
  );
}
