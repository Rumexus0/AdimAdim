"use client";

import { useTranslations } from "next-intl";
import type { Verification } from "@/lib/schemas";

const STYLES = {
  verified: { bg: "var(--ok-soft)", fg: "var(--ok)", icon: "✓" },
  partial: { bg: "var(--warn-soft)", fg: "var(--warn)", icon: "⚠" },
  unverified: { bg: "var(--surface-muted)", fg: "var(--text-muted)", icon: "?" },
  failed: { bg: "var(--bad-soft)", fg: "var(--bad)", icon: "✕" },
} as const;

export function VerificationBadge({ verification }: { verification: Verification }) {
  const t = useTranslations("verification");
  const st = STYLES[verification.status];

  return (
    <div
      className="inline-flex flex-col gap-1"
      data-testid="verification-badge"
      data-status={verification.status}
    >
      <span
        className="inline-flex items-center gap-1.5 rounded-full px-3 py-1 text-sm font-semibold w-fit border"
        style={{ backgroundColor: st.bg, color: st.fg, borderColor: st.fg }}
        title={verification.detail}
      >
        <span aria-hidden="true">{st.icon}</span>
        <span>{t(verification.status)}</span>
      </span>
      {verification.detail && (
        <p className="text-xs" style={{ color: "var(--text-muted)" }}>
          {verification.method && verification.method !== "none" ? `${verification.method} — ` : ""}
          {verification.detail}
        </p>
      )}
    </div>
  );
}
