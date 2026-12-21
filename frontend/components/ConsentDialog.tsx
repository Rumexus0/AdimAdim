"use client";

import { useEffect, useState } from "react";
import Link from "next/link";
import { useLocale, useTranslations } from "next-intl";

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
      className="fixed inset-x-0 bottom-0 z-50 p-4 no-print"
    >
      <div className="card mx-auto max-w-3xl p-4 sm:p-5 shadow-xl flex flex-col sm:flex-row sm:items-center gap-4">
        <div className="space-y-1 text-sm flex-1">
          <h2 id="consent-title" className="font-bold">
            {t("title")}
          </h2>
          <p style={{ color: "var(--text-muted)" }}>{t("body")}</p>
          <Link href={privacyHref} className="underline text-xs" style={{ color: "var(--accent)" }}>
            {t("link")}
          </Link>
        </div>
        <button type="button" className="btn-primary whitespace-nowrap" onClick={accept}>
          {t("accept")}
        </button>
      </div>
    </div>
  );
}
