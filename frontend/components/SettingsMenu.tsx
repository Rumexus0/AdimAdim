"use client";

import Link from "next/link";
import { useEffect, useRef, useState } from "react";
import { useTheme } from "next-themes";
import { useLocale, useTranslations } from "next-intl";
import { usePathname, useRouter } from "next/navigation";
import { Bookmark, LogOut, Monitor, Moon, Settings2, ShieldCheck, ShieldEllipsis, Sun, User } from "lucide-react";
import { authClient } from "@/lib/auth-client";

interface SettingsMenuProps {
  decimals?: number | null;
  onDecimalsChange?: (val: number | null) => void;
}

const THEME_ICONS = { light: Sun, dark: Moon, system: Monitor } as const;

export function SettingsMenu({ decimals, onDecimalsChange }: SettingsMenuProps) {
  const t = useTranslations("settings");
  const { theme, setTheme } = useTheme();
  const { data: session } = authClient.useSession();
  const locale = useLocale();
  const pathname = usePathname();
  const router = useRouter();
  const [open, setOpen] = useState(false);
  const [mounted, setMounted] = useState(false);
  const wrapRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    setMounted(true);
  }, []);

  useEffect(() => {
    if (!open) return;
    const onDocClick = (e: MouseEvent) => {
      if (wrapRef.current && !wrapRef.current.contains(e.target as Node)) {
        setOpen(false);
      }
    };
    const onKey = (e: KeyboardEvent) => {
      if (e.key === "Escape") setOpen(false);
    };
    document.addEventListener("mousedown", onDocClick);
    document.addEventListener("keydown", onKey);
    return () => {
      document.removeEventListener("mousedown", onDocClick);
      document.removeEventListener("keydown", onKey);
    };
  }, [open]);

  const switchLocale = (target: "tr" | "en") => {
    if (target === locale) return;
    const stripped = pathname.replace(/^\/(tr|en)(?=\/|$)/, "") || "/";
    const nextPath = target === "tr" ? stripped : `/en${stripped === "/" ? "" : stripped}`;
    router.push(nextPath);
  };

  const tn = useTranslations("nav");
  const prefix = locale === "en" ? "/en" : "";

  return (
    <div ref={wrapRef} className="relative">
      <button
        type="button"
        className="btn-secondary p-2 min-h-[38px] min-w-[38px]"
        aria-label={tn("settings")}
        aria-expanded={open}
        aria-haspopup="menu"
        onClick={() => setOpen((o) => !o)}
      >
        <Settings2 className="h-4 w-4" strokeWidth={1.6} />
      </button>
      {open && (
        <div
          role="menu"
          className="card absolute right-0 mt-2 w-[min(17rem,calc(100vw-2rem))] p-4 z-40 space-y-4 text-sm enter-rise"
          style={{ boxShadow: "var(--shadow-md)" }}
        >
          <div className="sm:hidden pb-3 border-b space-y-1" style={{ borderColor: "var(--border)" }}>
            <Link href={`${prefix}/account`} onClick={() => setOpen(false)} className="btn-ghost w-full justify-start text-xs py-2">
              <User className="h-3.5 w-3.5" strokeWidth={1.6} />
              <span>{locale === "en" ? "My Account & Questions" : "Hesabım ve Sorularım"}</span>
            </Link>
            <Link href={`${prefix}/history`} onClick={() => setOpen(false)} className="btn-ghost w-full justify-start text-xs py-2">
              <Bookmark className="h-3.5 w-3.5" strokeWidth={1.6} />
              <span>{tn("history")}</span>
            </Link>
            <Link href={`${prefix}/privacy`} onClick={() => setOpen(false)} className="btn-ghost w-full justify-start text-xs py-2">
              <ShieldCheck className="h-3.5 w-3.5" strokeWidth={1.6} />
              <span>{tn("privacy")}</span>
            </Link>
            <Link href={`${prefix}/admin`} onClick={() => setOpen(false)} className="btn-ghost w-full justify-start text-xs py-2">
              <ShieldEllipsis className="h-3.5 w-3.5" strokeWidth={1.6} />
              <span>{tn("admin")}</span>
            </Link>
            {session?.user && (
              <button
                type="button"
                onClick={() => {
                  setOpen(false);
                  authClient.signOut();
                }}
                className="btn-ghost min-[400px]:hidden w-full justify-start text-xs py-2"
                style={{ color: "var(--bad)" }}
              >
                <LogOut className="h-3.5 w-3.5" strokeWidth={1.6} />
                <span>{tn("logout")}</span>
              </button>
            )}
          </div>
          <div>
            <div className="text-xs font-medium mb-2" style={{ color: "var(--text-muted)" }}>
              {t("theme")}
            </div>
            <div className="grid grid-cols-3 gap-1.5">
              {(["light", "dark", "system"] as const).map((th) => {
                const Icon = THEME_ICONS[th];
                const active = mounted && theme === th;
                return (
                  <button
                    key={th}
                    type="button"
                    onClick={() => setTheme(th)}
                    className="inline-flex items-center justify-center gap-1 rounded-lg px-2 py-1.5 border text-xs font-medium transition-colors"
                    style={{
                      borderColor: active ? "var(--accent)" : "var(--border)",
                      backgroundColor: active ? "var(--accent-soft)" : "transparent",
                      color: active ? "var(--accent)" : "var(--text-secondary)",
                    }}
                  >
                    <Icon className="h-3.5 w-3.5" strokeWidth={1.5} />
                    <span>{t(th)}</span>
                  </button>
                );
              })}
            </div>
          </div>

          <div>
            <div className="text-xs font-medium mb-2" style={{ color: "var(--text-muted)" }}>
              {t("language")}
            </div>
            <div className="grid grid-cols-2 gap-1.5">
              {(["tr", "en"] as const).map((lng) => {
                const active = locale === lng;
                return (
                  <button
                    key={lng}
                    type="button"
                    onClick={() => {
                      setOpen(false);
                      switchLocale(lng);
                    }}
                    className="rounded-lg px-2 py-1.5 border text-xs font-medium transition-colors"
                    style={{
                      borderColor: active ? "var(--accent)" : "var(--border)",
                      backgroundColor: active ? "var(--accent-soft)" : "transparent",
                      color: active ? "var(--accent)" : "var(--text-secondary)",
                    }}
                  >
                    {lng === "tr" ? "Türkçe" : "English"}
                  </button>
                );
              })}
            </div>
          </div>

          {typeof onDecimalsChange === "function" && (
            <div>
              <label htmlFor="decimals-select" className="text-xs font-medium block mb-2" style={{ color: "var(--text-muted)" }}>
                {t("decimals")}
              </label>
              <select
                id="decimals-select"
                value={decimals === null || decimals === undefined ? "auto" : String(decimals)}
                onChange={(e) => onDecimalsChange(e.target.value === "auto" ? null : Number(e.target.value))}
                className="input-field w-full px-2.5 py-1.5 text-xs"
              >
                <option value="auto">{t("sigFigs")}</option>
                {[0, 1, 2, 3, 4, 5].map((n) => (
                  <option key={n} value={n}>
                    {n}
                  </option>
                ))}
              </select>
            </div>
          )}
        </div>
      )}
    </div>
  );
}
