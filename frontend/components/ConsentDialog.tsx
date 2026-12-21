"use client";

import { useEffect, useState } from "react";
import Link from "next/link";
import { useLocale, useTranslations } from "next-intl";
import { ShieldCheck } from "lucide-react";

const CONSENT_KEY = "adimadim_consent_v1";

export function ConsentDialog() {
  const t = useTranslations("consent");
  const locale = useLocale();
  const [visible, setVisible] = useState(false);

  useEffect(() => {
    try {
      if (!localStorage.getItem(CONSENT_KEY)) {
        setVisible(true);
      }
    } catch {
      // ignore storage errors
    }
  }, []);

  if (!visible) return null;

  const accept = async () => {
    try {
      localStorage.setItem(CONSENT_KEY, new Date().toISOString());
    } catch {
      // ignore
    }
    setVisible(false);
    try {
      await fetch("/api/privacy", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ policy_version: "1.0", save_history_opt_in: false }),
      });
    } catch {
      // best effort
    }
  };

  const privacyHref = locale === "en" ? "/en/privacy" : "/privacy";

  return (
    <div
      role="dialog"
      aria-modal="true"
      aria-labelledby="consent-title"
      className="fixed inset-x-0 bottom-0 z-50 px-4 pt-3 no-print enter-rise"
      style={{ paddingBottom: "max(1rem, env(safe-area-inset-bottom))" }}
    >
      <div
        className="card mx-auto max-w-3xl p-4 sm:p-5 flex flex-col sm:flex-row sm:items-center gap-4"
        style={{ boxShadow: "var(--shadow-md)" }}
      >
        <div className="flex items-start gap-3 flex-1">
          <ShieldCheck className="h-5 w-5 shrink-0 mt-0.5" style={{ color: "var(--accent)" }} strokeWidth={1.6} />
          <div className="space-y-1 text-sm">
            <h2 id="consent-title" className="font-medium">
              {t("title")}
            </h2>
            <p className="text-xs leading-relaxed" style={{ color: "var(--text-secondary)" }}>
              {t("body")}
            </p>
            <Link href={privacyHref} className="underline underline-offset-2 text-xs" style={{ color: "var(--accent)" }}>
              {t("link")}
            </Link>
          </div>
        </div>
        <button type="button" className="btn-primary text-sm whitespace-nowrap" onClick={accept}>
          {t("accept")}
        </button>
      </div>
    </div>
  );
}
