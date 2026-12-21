"use client";

import { useTranslations } from "next-intl";
import { AlertTriangle, CheckCircle2, HelpCircle, XCircle } from "lucide-react";
import type { Verification } from "@/lib/schemas";

const STYLES = {
  verified: { bg: "var(--ok-soft)", fg: "var(--ok)", Icon: CheckCircle2 },
  partial: { bg: "var(--warn-soft)", fg: "var(--warn)", Icon: AlertTriangle },
  unverified: { bg: "var(--surface-muted)", fg: "var(--text-secondary)", Icon: HelpCircle },
  failed: { bg: "var(--bad-soft)", fg: "var(--bad)", Icon: XCircle },
} as const;

export function VerificationBadge({ verification }: { verification: Verification }) {
  const t = useTranslations("verification");
  const st = STYLES[verification.status];
  const Icon = st.Icon;

  return (
    <div
      className="flex flex-col items-start sm:items-end gap-1.5"
      data-testid="verification-badge"
      data-status={verification.status}
    >
      <span
        className="inline-flex items-center gap-1.5 rounded-full px-3 py-1 text-xs font-medium border w-fit"
        style={{
          backgroundColor: st.bg,
          color: st.fg,
          borderColor: "color-mix(in srgb, currentColor 28%, transparent)",
        }}
        title={verification.detail}
      >
        <Icon className="h-3.5 w-3.5 shrink-0" strokeWidth={1.7} aria-hidden="true" />
        <span>{t(verification.status)}</span>
      </span>
      {verification.detail && (
        <p className="text-xs max-w-sm sm:text-right leading-relaxed" style={{ color: "var(--text-muted)" }}>
          {verification.method && verification.method !== "none" ? `${verification.method} · ` : ""}
          {verification.detail}
        </p>
      )}
    </div>
  );
}
