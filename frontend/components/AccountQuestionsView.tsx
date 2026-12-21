"use client";

import { useEffect, useMemo, useState } from "react";
import Link from "next/link";
import { useLocale } from "next-intl";
import {
  ArrowLeft,
  Bookmark,
  BookmarkCheck,
  Clock,
  ExternalLink,
  FileDown,
  MessageSquare,
  Search,
  Trash2,
} from "lucide-react";
import { authClient } from "@/lib/auth-client";
import { subjectLabel, type Locale } from "@/lib/labels";
import { AccountAvatar } from "./AccountAvatar";
import { PageHeader } from "./PageHeader";
import { RichMathText } from "./RichMathText";
import { StepSkeleton } from "./Skeletons";

export interface HistoryItem {
  id: string;
  subject: string;
  topic: string;
  difficulty?: string;
  mode?: string;
  saved?: boolean;
  verification_status: string;
  latex: string;
  final_latex: string;
  choice?: string | null;
  followup_count?: number;
  expires_at?: string | null;
  created_at: string;
}

interface Summary {
  total: number;
  saved: number;
  verified: number;
  followups: number;
}

const VER_STYLE: Record<string, { bg: string; fg: string; tr: string; en: string }> = {
  verified: { bg: "var(--ok-soft)", fg: "var(--ok)", tr: "Doğrulandı", en: "Verified" },
  partial: { bg: "var(--warn-soft)", fg: "var(--warn)", tr: "Kısmi doğrulama", en: "Partially verified" },
  failed: { bg: "var(--bad-soft)", fg: "var(--bad)", tr: "Başarısız", en: "Failed" },
  unverified: { bg: "var(--surface-muted)", fg: "var(--text-muted)", tr: "Doğrulanamadı", en: "Unverified" },
};

function formatDate(iso: string, locale: Locale): string {
  try {
    return new Intl.DateTimeFormat(locale === "en" ? "en-US" : "tr-TR", {
      dateStyle: "medium",
      timeStyle: "short",
    }).format(new Date(iso));
  } catch {
    return "";
  }
}

export function AccountQuestionsView({ mode }: { mode: "account" | "history" }) {
  const locale = (useLocale() === "en" ? "en" : "tr") as Locale;
  const prefix = locale === "en" ? "/en" : "";
  const isEn = locale === "en";
  const { data: session, isPending: authLoading } = authClient.useSession();

  const [items, setItems] = useState<HistoryItem[]>([]);
  const [summary, setSummary] = useState<Summary>({ total: 0, saved: 0, verified: 0, followups: 0 });
  const [loading, setLoading] = useState(true);
  const [scope, setScope] = useState<"all" | "saved" | "recent">(mode === "history" ? "saved" : "all");
  const [subjectFilter, setSubjectFilter] = useState<string>("all");
  const [query, setQuery] = useState("");
  const [busyId, setBusyId] = useState<string | null>(null);

  const loadHistory = async () => {
    setLoading(true);
    try {
      const r = await fetch("/api/history");
      if (r.ok) {
        const d = await r.json();
        const list: HistoryItem[] = d.items || [];
        setItems(list);
        setSummary(
          d.summary || {
            total: list.length,
            saved: list.filter((it) => it.saved).length,
            verified: list.filter((it) => it.verification_status === "verified").length,
            followups: list.reduce((acc, it) => acc + (it.followup_count || 0), 0),
          }
        );
      } else {
        setItems([]);
      }
    } catch {
      setItems([]);
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    loadHistory();
  }, [session?.user?.id]);

  const toggleSave = async (item: HistoryItem) => {
    setBusyId(item.id);
    try {
      const nextSaved = !item.saved;
      const r = await fetch(`/api/solutions/${encodeURIComponent(item.id)}/save`, {
        method: "PATCH",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ saved: nextSaved }),
      });
      if (r.ok) {
        const updated = await r.json();
        setItems((prev) => {
          const next = prev.map((it) =>
            it.id === item.id ? { ...it, saved: Boolean(updated.saved), expires_at: updated.expires_at } : it
          );
          setSummary({
            total: next.length,
            saved: next.filter((it) => it.saved).length,
            verified: next.filter((it) => it.verification_status === "verified").length,
            followups: next.reduce((acc, it) => acc + (it.followup_count || 0), 0),
          });
          return next;
        });
      }
    } finally {
      setBusyId(null);
    }
  };

  const removeItem = async (id: string) => {
    setBusyId(id);
    try {
      const r = await fetch(`/api/solutions/${encodeURIComponent(id)}`, { method: "DELETE" });
      if (r.ok) {
        setItems((prev) => {
          const next = prev.filter((it) => it.id !== id);
          setSummary({
            total: next.length,
            saved: next.filter((it) => it.saved).length,
            verified: next.filter((it) => it.verification_status === "verified").length,
            followups: next.reduce((acc, it) => acc + (it.followup_count || 0), 0),
          });
          return next;
        });
      }
    } finally {
      setBusyId(null);
    }
  };

  const subjects = useMemo(() => Array.from(new Set(items.map((it) => it.subject))), [items]);

  const filtered = useMemo(() => {
    const q = query.trim().toLowerCase();
    return items.filter((it) => {
      if (scope === "saved" && !it.saved) return false;
      if (scope === "recent" && it.saved) return false;
      if (subjectFilter !== "all" && it.subject !== subjectFilter) return false;
      if (q) {
        const hay = `${it.topic} ${it.latex} ${it.final_latex} ${subjectLabel(it.subject, locale)}`.toLowerCase();
        if (!hay.includes(q)) return false;
      }
      return true;
    });
  }, [items, scope, subjectFilter, query, locale]);

  const user = session?.user;

  return (
    <div className="min-h-screen flex flex-col">
      <PageHeader active={mode === "account" ? "account" : "history"} />

      <main className="mx-auto max-w-4xl w-full flex-1 px-4 sm:px-6 py-8 sm:py-10 space-y-6">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div className="space-y-1">
            <h1 className="font-display text-3xl font-medium tracking-tight">
              {mode === "account"
                ? isEn
                  ? "My Account & Questions"
                  : "Hesabım ve Sorularım"
                : isEn
                ? "Saved Solutions"
                : "Çözüm Geçmişi"}
            </h1>
            <p className="text-sm" style={{ color: "var(--text-muted)" }}>
              {isEn
                ? "View all your solved questions, follow-up chats, and permanently saved solutions."
                : "Çözdüğün tüm sorular, takip sohbetleri ve kalıcı olarak kaydettiğin çözümler burada."}
            </p>
          </div>
          <Link href={prefix || "/"} className="btn-secondary text-xs">
            <ArrowLeft className="h-3.5 w-3.5" strokeWidth={1.6} />
            <span>{isEn ? "Solve question" : "Yeni Soru Çöz"}</span>
          </Link>
        </div>

        {!authLoading && user && (
          <section className="card p-5 sm:p-6 space-y-5 enter-rise">
            <div className="flex flex-wrap items-center justify-between gap-4">
              <div className="flex items-center gap-3.5 min-w-0">
                <AccountAvatar src={user.image} name={user.name} email={user.email} size="lg" />
                <div className="min-w-0">
                  <div className="font-semibold text-base truncate">{user.name || user.email}</div>
                  <div className="text-xs truncate" style={{ color: "var(--text-muted)" }}>
                    {user.email}
                  </div>
                </div>
              </div>
              <div className="text-xs rounded-lg border px-3 py-1.5" style={{ borderColor: "var(--border)", color: "var(--text-secondary)" }}>
                {isEn ? "Daily quota: 50 solves" : "Günlük limit: 50 çözüm"}
              </div>
            </div>

            <div className="grid grid-cols-2 sm:grid-cols-4 gap-2.5 pt-3 border-t" style={{ borderColor: "var(--border)" }}>
              {[
                { label: isEn ? "Active / Solved" : "Toplam Soru", value: summary.total },
                { label: isEn ? "Saved" : "Kalıcı Kayıt", value: summary.saved },
                { label: isEn ? "Verified" : "Doğrulanan", value: summary.verified },
                { label: isEn ? "Follow-ups" : "Takip Sorusu", value: summary.followups },
              ].map((s) => (
                <div
                  key={s.label}
                  className="rounded-xl p-3 border"
                  style={{ backgroundColor: "var(--surface-muted)", borderColor: "var(--border)" }}
                >
                  <div className="text-[11px] font-medium" style={{ color: "var(--text-muted)" }}>
                    {s.label}
                  </div>
                  <div className="font-mono-num text-xl font-semibold mt-0.5">{s.value}</div>
                </div>
              ))}
            </div>
          </section>
        )}

        {!authLoading && !user ? (
          <div className="card p-8 text-center space-y-3 enter-rise">
            <p className="font-medium text-sm">
              {isEn ? "Sign in to view your solved questions" : "Çözdüğün soruları görmek için giriş yap"}
            </p>
            <p className="text-xs max-w-md mx-auto" style={{ color: "var(--text-muted)" }}>
              {isEn
                ? "Guest questions are deleted automatically within 1 hour for privacy."
                : "Misafir olarak çözülen sorular gizlilik gereği 1 saat içinde otomatik silinir."}
            </p>
            <div className="pt-1">
              <Link href={`${prefix}/login`} className="btn-primary text-xs">
                {isEn ? "Sign in" : "Giriş Yap"}
              </Link>
            </div>
          </div>
        ) : loading ? (
          <StepSkeleton count={3} />
        ) : (
          <div className="space-y-4 enter-rise">
            {items.length > 0 && (
              <div className="flex flex-col sm:flex-row gap-2.5 sm:items-center justify-between">
                <div className="flex flex-wrap gap-1.5">
                  {(
                    [
                      { id: "all", label: isEn ? `All (${summary.total})` : `Tümü (${summary.total})` },
                      { id: "saved", label: isEn ? `Saved (${summary.saved})` : `Kalıcı (${summary.saved})` },
                      { id: "recent", label: isEn ? "Recent (1h)" : "Geçici (1 sa)" },
                    ] as const
                  ).map((tab) => {
                    const active = scope === tab.id;
                    return (
                      <button
                        key={tab.id}
                        type="button"
                        onClick={() => setScope(tab.id)}
                        className="rounded-lg px-3 py-1.5 text-xs font-medium border transition-colors"
                        style={{
                          borderColor: active ? "var(--accent)" : "var(--border)",
                          backgroundColor: active ? "var(--accent-soft)" : "var(--surface)",
                          color: active ? "var(--accent)" : "var(--text-secondary)",
                        }}
                      >
                        {tab.label}
                      </button>
                    );
                  })}
                  {subjects.length > 1 && (
                    <select
                      aria-label={isEn ? "Filter by subject" : "Derse göre filtrele"}
                      value={subjectFilter}
                      onChange={(e) => setSubjectFilter(e.target.value)}
                      className="input-field px-2.5 py-1.5 text-xs"
                    >
                      <option value="all">{isEn ? "All subjects" : "Tüm dersler"}</option>
                      {subjects.map((sub) => (
                        <option key={sub} value={sub}>
                          {subjectLabel(sub, locale)}
                        </option>
                      ))}
                    </select>
                  )}
                </div>

                <div className="relative sm:w-60">
                  <Search
                    className="h-3.5 w-3.5 absolute left-3 top-1/2 -translate-y-1/2 pointer-events-none"
                    style={{ color: "var(--text-muted)" }}
                  />
                  <input
                    type="search"
                    value={query}
                    onChange={(e) => setQuery(e.target.value)}
                    placeholder={isEn ? "Search questions..." : "Sorularda ara..."}
                    className="input-field w-full pl-8 pr-3 py-1.5 text-xs"
                  />
                </div>
              </div>
            )}

            {filtered.length === 0 ? (
              <div className="card p-8 sm:p-10 text-center space-y-3">
                <div
                  className="mx-auto inline-flex h-11 w-11 items-center justify-center rounded-full"
                  style={{ backgroundColor: "var(--surface-muted)", color: "var(--text-muted)" }}
                >
                  <Bookmark className="h-5 w-5" strokeWidth={1.5} />
                </div>
                <div className="space-y-1 max-w-md mx-auto">
                  <p className="font-medium text-sm">
                    {items.length === 0
                      ? isEn
                        ? "No solved questions yet"
                        : "Henüz çözülmüş soru yok"
                      : isEn
                      ? "No questions match this filter"
                      : "Bu filtreye uyan soru bulunamadı"}
                  </p>
                  <p className="text-xs leading-relaxed" style={{ color: "var(--text-muted)" }}>
                    {items.length === 0
                      ? isEn
                        ? "Solve a question while signed in to see it listed here."
                        : "Giriş yapmışken bir soru çözdüğünde otomatik olarak burada listelenir; istediğini kalıcı kaydedebilirsin."
                      : isEn
                      ? "Try switching the tab or clearing your search."
                      : "Yukarıdaki sekmeyi değiştirip veya aramayı temizleyip tekrar deneyebilirsin."}
                  </p>
                </div>
                {items.length === 0 && (
                  <Link href={prefix || "/"} className="btn-primary text-xs">
                    {isEn ? "Solve your first question" : "İlk soruyu çöz"}
                  </Link>
                )}
              </div>
            ) : (
              <div className="space-y-3">
                {filtered.map((it) => {
                  const badge = VER_STYLE[it.verification_status] || VER_STYLE.unverified;
                  const isBusy = busyId === it.id;
                  return (
                    <article
                      key={it.id}
                      className="card p-5 space-y-3 hover:border-[var(--border-strong)] transition-colors"
                    >
                      <div className="flex flex-wrap items-center justify-between gap-2 text-xs">
                        <div className="flex flex-wrap items-center gap-1.5">
                          <span
                            className="inline-flex items-center rounded-md px-2 py-0.5 font-medium border"
                            style={{
                              backgroundColor: "var(--surface-muted)",
                              borderColor: "var(--border)",
                              color: "var(--text-secondary)",
                            }}
                          >
                            {subjectLabel(it.subject, locale)}
                            {it.topic ? ` · ${it.topic}` : ""}
                          </span>
                          <span
                            className="inline-flex items-center rounded-md px-2 py-0.5 font-medium"
                            style={{ backgroundColor: badge.bg, color: badge.fg }}
                          >
                            {isEn ? badge.en : badge.tr}
                          </span>
                          {it.saved ? (
                            <span
                              className="inline-flex items-center gap-1 rounded-md px-2 py-0.5 font-medium"
                              style={{ backgroundColor: "var(--accent-soft)", color: "var(--accent)" }}
                            >
                              <BookmarkCheck className="h-3 w-3" strokeWidth={1.7} />
                              <span>{isEn ? "Saved" : "Kalıcı"}</span>
                            </span>
                          ) : (
                            <span
                              className="inline-flex items-center gap-1 rounded-md px-2 py-0.5"
                              style={{ backgroundColor: "var(--surface-muted)", color: "var(--text-muted)" }}
                            >
                              <Clock className="h-3 w-3" strokeWidth={1.7} />
                              <span>{isEn ? "Temp (1h)" : "Geçici (1 sa)"}</span>
                            </span>
                          )}
                          {(it.followup_count ?? 0) > 0 && (
                            <span
                              className="inline-flex items-center gap-1 rounded-md px-2 py-0.5 font-mono-num"
                              style={{ backgroundColor: "var(--surface-muted)", color: "var(--text-secondary)" }}
                            >
                              <MessageSquare className="h-3 w-3" strokeWidth={1.7} />
                              <span>{it.followup_count}</span>
                            </span>
                          )}
                        </div>
                        <span className="font-mono-num text-[11px]" style={{ color: "var(--text-muted)" }}>
                          {formatDate(it.created_at, locale)}
                        </span>
                      </div>

                      <div className="text-sm leading-relaxed line-clamp-3" style={{ color: "var(--text)" }}>
                        <RichMathText text={it.latex} />
                      </div>

                      <div
                        className="flex flex-wrap items-center justify-between gap-2 pt-3 border-t"
                        style={{ borderColor: "var(--border)" }}
                      >
                        <div className="text-xs flex items-center gap-2 min-w-0" style={{ color: "var(--text-secondary)" }}>
                          {it.choice && (
                            <span
                              className="font-mono-num inline-flex h-5 w-5 shrink-0 items-center justify-center rounded font-semibold"
                              style={{ backgroundColor: "var(--primary-bg)", color: "var(--primary-fg)" }}
                            >
                              {it.choice}
                            </span>
                          )}
                          {it.final_latex && (
                            <span className="truncate max-w-[260px]">
                              <RichMathText text={it.final_latex} />
                            </span>
                          )}
                        </div>

                        <div className="flex flex-wrap items-center gap-1.5">
                          <Link
                            href={`${prefix}/solution/${it.id}`}
                            className="btn-primary text-xs py-1.5 px-3"
                          >
                            <ExternalLink className="h-3.5 w-3.5" strokeWidth={1.6} />
                            <span>{isEn ? "Open" : "Çözümü Aç"}</span>
                          </Link>
                          <button
                            type="button"
                            disabled={isBusy}
                            onClick={() => toggleSave(it)}
                            className="btn-secondary text-xs py-1.5 px-2.5"
                            title={it.saved ? (isEn ? "Remove permanent save" : "Kalıcı kaydı kaldır") : isEn ? "Save permanently" : "Kalıcı kaydet"}
                          >
                            {it.saved ? (
                              <BookmarkCheck className="h-3.5 w-3.5" strokeWidth={1.6} style={{ color: "var(--accent)" }} />
                            ) : (
                              <Bookmark className="h-3.5 w-3.5" strokeWidth={1.6} />
                            )}
                            <span className="hidden sm:inline">
                              {it.saved ? (isEn ? "Saved" : "Kaydedildi") : isEn ? "Save" : "Kaydet"}
                            </span>
                          </button>
                          <Link
                            href={`${prefix}/solution/${it.id}/print`}
                            target="_blank"
                            rel="noopener"
                            className="btn-secondary text-xs py-1.5 px-2.5"
                            aria-label={isEn ? "Print / PDF" : "Yazdır / PDF"}
                          >
                            <FileDown className="h-3.5 w-3.5" strokeWidth={1.6} />
                          </Link>
                          <button
                            type="button"
                            disabled={isBusy}
                            onClick={() => removeItem(it.id)}
                            className="btn-ghost text-xs py-1.5 px-2"
                            style={{ color: "var(--bad)" }}
                            aria-label={isEn ? "Delete" : "Sil"}
                          >
                            <Trash2 className="h-3.5 w-3.5" strokeWidth={1.6} />
                          </button>
                        </div>
                      </div>
                    </article>
                  );
                })}
              </div>
            )}
          </div>
        )}
      </main>
    </div>
  );
}
