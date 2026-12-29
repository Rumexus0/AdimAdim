"use client";

import Link from "next/link";
import { useLocale, useTranslations } from "next-intl";
import { authClient } from "@/lib/auth-client";
import type { Locale } from "@/lib/labels";
import { AccountAvatar } from "./AccountAvatar";
import { BrandMark } from "./BrandMark";
import { SettingsMenu } from "./SettingsMenu";

interface PageHeaderProps {
  onBrandClick?: () => void;
  decimals?: number | null;
  onDecimalsChange?: (val: number | null) => void;
  active?: "solve" | "history" | "account" | "privacy" | "admin";
}

export function PageHeader({ onBrandClick, decimals, onDecimalsChange, active }: PageHeaderProps) {
  const t = useTranslations();
  const locale = (useLocale() === "en" ? "en" : "tr") as Locale;
  const prefix = locale === "en" ? "/en" : "";
  const { data: session } = authClient.useSession();

  const user = session?.user;

  const navClass = (key: PageHeaderProps["active"]) =>
    active === key
      ? "btn-ghost hidden sm:inline-flex text-[var(--text)] bg-[var(--surface-muted)]"
      : "btn-ghost hidden sm:inline-flex";

  return (
    <header
      className="sticky top-0 z-30 border-b no-print"
      style={{
        borderColor: "var(--border)",
        backgroundColor: "color-mix(in srgb, var(--bg) 92%, transparent)",
        backdropFilter: "blur(10px)",
        paddingTop: "env(safe-area-inset-top)",
        paddingLeft: "env(safe-area-inset-left)",
        paddingRight: "env(safe-area-inset-right)",
      }}
    >
      <div className="mx-auto max-w-5xl px-3 sm:px-6 h-16 flex items-center justify-between gap-2 sm:gap-3">
        {onBrandClick ? (
          <button
            type="button"
            onClick={onBrandClick}
            className="flex items-center gap-2 sm:gap-2.5 group shrink-0 min-h-[40px]"
          >
            <BrandMark />
            <span className="font-display text-base sm:text-lg font-semibold tracking-tight whitespace-nowrap">
              {t("brand")}
            </span>
          </button>
        ) : (
          <Link href={prefix || "/"} className="flex items-center gap-2 sm:gap-2.5 shrink-0 min-h-[40px]">
            <BrandMark />
            <span className="font-display text-base sm:text-lg font-semibold tracking-tight whitespace-nowrap">
              {t("brand")}
            </span>
          </Link>
        )}

        <nav className="flex items-center gap-1 sm:gap-1.5" aria-label="Main navigation">
          <Link href={`${prefix}/history`} className={navClass("history")}>
            {t("nav.history")}
          </Link>
          <Link href={`${prefix}/privacy`} className={navClass("privacy")}>
            {t("nav.privacy")}
          </Link>
          <Link
            href={`${prefix}/admin`}
            className={
              active === "admin"
                ? "btn-ghost hidden md:inline-flex text-[var(--text)] bg-[var(--surface-muted)]"
                : "btn-ghost hidden md:inline-flex"
            }
          >
            {t("nav.admin")}
          </Link>

          {user ? (
            <div className="flex items-center gap-1.5 pl-0.5 sm:pl-1">
              <Link
                href={`${prefix}/account`}
                data-testid="account-link"
                className="inline-flex items-center gap-2 rounded-full border p-1 sm:pr-2.5 text-xs font-medium min-h-[38px] min-w-[38px] justify-center max-w-[170px] transition-colors hover:border-[var(--border-strong)]"
                style={{
                  borderColor: active === "account" ? "var(--accent)" : "var(--border)",
                  backgroundColor: active === "account" ? "var(--accent-soft)" : "var(--surface)",
                  color: active === "account" ? "var(--accent)" : "var(--text-secondary)",
                }}
                aria-label={locale === "en" ? "My account & solved questions" : "Hesabım ve çözdüğüm sorular"}
                title={locale === "en" ? "My account & solved questions" : "Hesabım ve çözdüğüm sorular"}
              >
                <AccountAvatar src={user.image} name={user.name} email={user.email} size="sm" />
                <span className="hidden sm:inline truncate">{user.name || user.email}</span>
              </Link>
              <button
                type="button"
                className="btn-secondary hidden min-[400px]:inline-flex text-xs py-2 px-2.5 sm:px-3 whitespace-nowrap"
                onClick={() => authClient.signOut()}
              >
                {t("nav.logout")}
              </button>
            </div>
          ) : (
            <Link href={`${prefix}/login`} className="btn-secondary text-xs py-2 px-3 whitespace-nowrap">
              {t("nav.login")}
            </Link>
          )}

          <SettingsMenu decimals={decimals} onDecimalsChange={onDecimalsChange} />
        </nav>
      </div>
    </header>
  );
}
