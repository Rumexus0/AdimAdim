"use client";

import { useEffect, useState } from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { useLocale } from "next-intl";
import { AlertCircle, ArrowLeft, Check, Eye, EyeOff, Info, Loader2, ShieldCheck } from "lucide-react";
import { BrandMark } from "@/components/BrandMark";
import { MathBlock } from "@/components/MathBlock";
import { SettingsMenu } from "@/components/SettingsMenu";
import { authClient } from "@/lib/auth-client";

function GoogleGlyph() {
  return (
    <svg width="18" height="18" viewBox="0 0 24 24" aria-hidden="true" className="shrink-0">
      <path
        fill="#4285F4"
        d="M22.56 12.25c0-.78-.07-1.53-.2-2.25H12v4.26h5.92c-.26 1.37-1.04 2.53-2.21 3.31v2.77h3.57c2.08-1.92 3.28-4.74 3.28-8.09z"
      />
      <path
        fill="#34A853"
        d="M12 23c2.97 0 5.46-.98 7.28-2.66l-3.57-2.77c-.98.66-2.23 1.06-3.71 1.06-2.86 0-5.29-1.93-6.16-4.53H2.18v2.84C3.99 20.53 7.7 23 12 23z"
      />
      <path
        fill="#FBBC05"
        d="M5.84 14.09c-.22-.66-.35-1.36-.35-2.09s.13-1.43.35-2.09V7.07H2.18C1.43 8.55 1 10.22 1 12s.43 3.45 1.18 4.93l2.85-2.22.81-.62z"
      />
      <path
        fill="#EA4335"
        d="M12 5.38c1.62 0 3.06.56 4.21 1.64l3.15-3.15C17.45 2.09 14.97 1 12 1 7.7 1 3.99 3.47 2.18 7.07l3.66 2.84c.87-2.6 3.3-4.53 6.16-4.53z"
      />
    </svg>
  );
}

export default function LoginPage() {
  const router = useRouter();
  const locale = useLocale() === "en" ? "en" : "tr";
  const prefix = locale === "en" ? "/en" : "";
  const isEn = locale === "en";

  const [mode, setMode] = useState<"signin" | "signup">("signin");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [name, setName] = useState("");
  const [showPassword, setShowPassword] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(false);
  const [googleLoading, setGoogleLoading] = useState(false);
  const [googleEnabled, setGoogleEnabled] = useState<boolean | null>(null);

  useEffect(() => {
    fetch("/api/auth/providers")
      .then((r) => (r.ok ? r.json() : { google: false }))
      .then((d) => setGoogleEnabled(Boolean(d.google)))
      .catch(() => setGoogleEnabled(false));
    const params = new URLSearchParams(window.location.search);
    const oauthErr = params.get("error");
    if (oauthErr) {
      const map: Record<string, string> = {
        account_not_linked: isEn
          ? "This email already exists and could not be linked to Google."
          : "Bu e-posta zaten kayıtlı olduğu için Google hesabıyla eşleştirilemedi.",
        access_denied: isEn ? "Google sign-in was cancelled." : "Google ile giriş iptal edildi.",
      };
      setError(
        map[oauthErr] ||
          (isEn ? `Sign-in failed (${oauthErr}).` : `Giriş başarısız oldu (${oauthErr}).`)
      );
    }
  }, [isEn]);

  const submit = async (e: React.FormEvent) => {
    e.preventDefault();
    setError(null);
    setLoading(true);
    try {
      const res =
        mode === "signin"
          ? await authClient.signIn.email({ email, password })
          : await authClient.signUp.email({ email, password, name: name.trim() || email.split("@")[0] });
      if (res.error) {
        setError(res.error.message || (isEn ? "Authentication failed." : "E-posta veya şifre hatalı."));
      } else {
        router.push(prefix || "/");
      }
    } catch {
      setError(isEn ? "Could not reach server." : "Sunucuya ulaşılamadı. Lütfen tekrar deneyin.");
    } finally {
      setLoading(false);
    }
  };

  const signInGoogle = async () => {
    setError(null);
    setGoogleLoading(true);
    try {
      const res = await authClient.signIn.social({
        provider: "google",
        callbackURL: prefix || "/",
        errorCallbackURL: `${prefix}/login`,
      });
      if (res?.error) {
        setError(
          res.error.message ||
            (isEn ? "Google sign-in could not start." : "Google ile giriş başlatılamadı.")
        );
        setGoogleLoading(false);
      }
    } catch {
      setError(
        isEn
          ? "Could not connect to Google sign-in."
          : "Google giriş bağlantısı kurulamadı. Lütfen tekrar deneyin."
      );
      setGoogleLoading(false);
    }
  };

  const accountFacts = isEn
    ? [
        { title: "50 solved questions per day", desc: "10× higher daily limit compared to anonymous guest sessions (5/day)." },
        { title: "Personal question notebook", desc: "Archive solved problems for 1 day (24h, max 10 MB per file), reopen steps, and export PDFs." },
        { title: "Persistent follow-up discussions", desc: "Continue asking follow-up questions on any saved problem without losing context." },
        { title: "Full KVKK & GDPR control", desc: "Zero ad cookies; download your entire history as JSON or erase your account in one click." },
      ]
    : [
        { title: "Günlük 50 soru çözüm hakkı", desc: "Misafir oturumundaki 5 soru sınırına kıyasla tüm derslerde 10 kat daha geniş günlük kota." },
        { title: "24 saatlik çözüm arşivi", desc: "Çözdüğün soruları 1 gün (24 sa, maks. 10 MB dosya sınırı) boyunca sakla, filtrele veya PDF al." },
        { title: "Kaldığın yerden takip sohbeti", desc: "Kaydettiğin bir sorunun çözüm adımları üzerine daha sonra yeni sorular sormaya devam et." },
        { title: "KVKK uyumlu tam veri kontrolü", desc: "Reklam çerezi yoktur; tüm kayıtlarını tek tıkla JSON olarak indirebilir veya hesabını anında silebilirsin." },
      ];

  return (
    <div className="min-h-dvh flex flex-col">
      <header className="mx-auto w-full max-w-5xl px-4 sm:px-6 h-16 flex items-center justify-between">
        <Link href={prefix || "/"} className="flex items-center gap-2.5">
          <BrandMark />
          <span className="font-display text-lg font-semibold tracking-tight">AdimAdim AI</span>
        </Link>
        <div className="flex items-center gap-2">
          <Link href={prefix || "/"} className="btn-ghost text-xs">
            <ArrowLeft className="h-3.5 w-3.5" strokeWidth={1.6} />
            <span>{isEn ? "Back to Solver" : "Soru Çözücüye Dön"}</span>
          </Link>
          <SettingsMenu />
        </div>
      </header>

      <main className="mx-auto max-w-5xl w-full flex-1 flex items-center px-4 sm:px-6 py-8 sm:py-12">
        <div className="w-full grid grid-cols-1 lg:grid-cols-12 gap-8 lg:gap-10 items-center enter-rise">
          <section className="lg:col-span-7 space-y-6 order-2 lg:order-1">
            <div className="space-y-2.5 max-w-xl">
              <h1 className="font-display text-3xl sm:text-4xl font-medium tracking-tight leading-[1.14]">
                {isEn
                  ? "Keep your worked solutions, proofs, and follow-up notes in one study notebook"
                  : "Çözdüğün soruları, kanıt adımlarını ve takip notlarını tek bir çalışma defterinde tut"}
              </h1>
              <p className="text-sm sm:text-[15px] leading-relaxed" style={{ color: "var(--text-secondary)" }}>
                {isEn
                  ? "Signing in is free and optional. Use an account when preparing for TYT, AYT, LGS, or school exams so important solutions stay organized instead of expiring after one hour."
                  : "Üyelik ücretsizdir ve zorunlu değildir. Sınav hazırlığında önemli gördüğün çözümlerin 1 saat sonunda silinmemesi ve ders ders arşivlenmesi için hesabını kullanabilirsin."}
              </p>
            </div>

            <ul className="space-y-3.5 border-t pt-5" style={{ borderColor: "var(--border)" }}>
              {accountFacts.map((item) => (
                <li key={item.title} className="flex items-start gap-3">
                  <span
                    className="mt-0.5 inline-flex h-5 w-5 shrink-0 items-center justify-center rounded-full border"
                    style={{
                      backgroundColor: "var(--accent-soft)",
                      borderColor: "color-mix(in srgb, var(--accent) 28%, transparent)",
                      color: "var(--accent)",
                    }}
                    aria-hidden="true"
                  >
                    <Check className="h-3 w-3" strokeWidth={2} />
                  </span>
                  <div className="space-y-0.5 text-sm">
                    <div className="font-medium" style={{ color: "var(--text)" }}>
                      {item.title}
                    </div>
                    <p className="text-xs sm:text-sm leading-relaxed" style={{ color: "var(--text-secondary)" }}>
                      {item.desc}
                    </p>
                  </div>
                </li>
              ))}
            </ul>

            <div
              className="card p-4 flex flex-wrap items-center justify-between gap-3 text-xs"
              style={{ backgroundColor: "var(--surface-muted)" }}
            >
              <div className="space-y-0.5">
                <div className="font-medium" style={{ color: "var(--text)" }}>
                  {isEn ? "Independent symbolic verification on every quantitative step" : "Sayısal sorularda bağımsız sembolik doğrulama"}
                </div>
                <div style={{ color: "var(--text-muted)" }}>
                  SymPy · pint · OpenCV · RDKit
                </div>
              </div>
              <div
                className="rounded-lg border px-3 py-1.5"
                style={{ backgroundColor: "var(--surface)", borderColor: "var(--border)" }}
              >
                <MathBlock latex={"\\int_0^2 (3x^2 - 1)\\,dx = 6"} display={false} />
              </div>
            </div>
          </section>

          <section className="lg:col-span-5 order-1 lg:order-2">
            <div className="card p-6 sm:p-7 space-y-5" style={{ boxShadow: "var(--shadow-md)" }}>
              <div
                className="grid grid-cols-2 rounded-lg p-1 border"
                role="tablist"
                aria-label={isEn ? "Authentication mode" : "Giriş veya kayıt seçimi"}
                style={{ backgroundColor: "var(--surface-muted)", borderColor: "var(--border)" }}
              >
                <button
                  type="button"
                  role="tab"
                  aria-selected={mode === "signin"}
                  onClick={() => {
                    setError(null);
                    setMode("signin");
                  }}
                  className="rounded-md py-1.5 text-xs font-medium transition-colors"
                  style={{
                    backgroundColor: mode === "signin" ? "var(--surface)" : "transparent",
                    color: mode === "signin" ? "var(--text)" : "var(--text-secondary)",
                  }}
                >
                  {isEn ? "Sign in" : "Giriş Yap"}
                </button>
                <button
                  type="button"
                  role="tab"
                  aria-selected={mode === "signup"}
                  onClick={() => {
                    setError(null);
                    setMode("signup");
                  }}
                  className="rounded-md py-1.5 text-xs font-medium transition-colors"
                  style={{
                    backgroundColor: mode === "signup" ? "var(--surface)" : "transparent",
                    color: mode === "signup" ? "var(--text)" : "var(--text-secondary)",
                  }}
                >
                  {isEn ? "Create account" : "Hesap Oluştur"}
                </button>
              </div>

              <div className="space-y-1">
                <h2 className="font-display text-2xl font-medium tracking-tight">
                  {mode === "signin"
                    ? isEn
                      ? "Sign in to your account"
                      : "Hesabına giriş yap"
                    : isEn
                    ? "Open a free study account"
                    : "Ücretsiz çalışma hesabı aç"}
                </h2>
                <p className="text-xs leading-relaxed" style={{ color: "var(--text-muted)" }}>
                  {mode === "signin"
                    ? isEn
                      ? "Continue with Google or your registered email address."
                      : "Google hesabınla veya kayıtlı e-posta adresinle devam edebilirsin."
                    : isEn
                    ? "Use Google in one click or register with an email and password."
                    : "Tek tıkla Google ile bağlanabilir veya e-posta ve şifre belirleyebilirsin."}
                </p>
              </div>

              <div className="space-y-2.5">
                <button
                  type="button"
                  data-testid="google-signin-btn"
                  disabled={googleLoading || googleEnabled === false}
                  onClick={signInGoogle}
                  className="btn-secondary w-full py-2.5 text-sm font-medium"
                  style={{ backgroundColor: "var(--surface)", borderColor: "var(--border-strong)" }}
                >
                  {googleLoading ? <Loader2 className="h-4 w-4 animate-spin" /> : <GoogleGlyph />}
                  <span>{isEn ? "Continue with Google" : "Google ile devam et"}</span>
                </button>

                {googleEnabled === false && (
                  <div
                    className="flex items-start gap-2 rounded-lg border p-3 text-xs leading-relaxed"
                    style={{
                      backgroundColor: "var(--surface-muted)",
                      borderColor: "var(--border)",
                      color: "var(--text-secondary)",
                    }}
                  >
                    <Info className="h-4 w-4 shrink-0 mt-0.5" strokeWidth={1.6} style={{ color: "var(--accent)" }} />
                    <div className="space-y-1">
                      <p className="font-medium" style={{ color: "var(--text)" }}>
                        {isEn ? "Google OAuth setup required" : "Google ile giriş yerel ortamda yapılandırılmamış"}
                      </p>
                      <p>
                        {isEn ? (
                          <>
                            Add <code className="font-mono-num">GOOGLE_CLIENT_ID</code> and{" "}
                            <code className="font-mono-num">GOOGLE_CLIENT_SECRET</code> to{" "}
                            <code className="font-mono-num">frontend/.env.local</code>.
                          </>
                        ) : (
                          <>
                            <code className="font-mono-num">frontend/.env.local</code> içine{" "}
                            <code className="font-mono-num">GOOGLE_CLIENT_ID</code> ve{" "}
                            <code className="font-mono-num">GOOGLE_CLIENT_SECRET</code> ekleyin.
                          </>
                        )}
                      </p>
                    </div>
                  </div>
                )}
              </div>

              <div className="flex items-center gap-3">
                <span className="h-px flex-1" style={{ backgroundColor: "var(--border)" }} />
                <span className="text-xs" style={{ color: "var(--text-muted)" }}>
                  {isEn ? "or with email" : "veya e-posta ile"}
                </span>
                <span className="h-px flex-1" style={{ backgroundColor: "var(--border)" }} />
              </div>

              <form onSubmit={submit} className="space-y-3.5 text-sm">
                {mode === "signup" && (
                  <div className="space-y-1">
                    <label htmlFor="auth-name" className="text-xs font-medium block" style={{ color: "var(--text-secondary)" }}>
                      {isEn ? "Full name" : "Ad Soyad"}
                    </label>
                    <input
                      id="auth-name"
                      type="text"
                      autoComplete="name"
                      placeholder={isEn ? "Your name" : "Örn: Ayşe Yılmaz"}
                      value={name}
                      onChange={(e) => setName(e.target.value)}
                      className="input-field w-full px-3.5 py-2.5 text-sm"
                    />
                  </div>
                )}

                <div className="space-y-1">
                  <label htmlFor="auth-email" className="text-xs font-medium block" style={{ color: "var(--text-secondary)" }}>
                    {isEn ? "Email address" : "E-posta"}
                  </label>
                  <input
                    id="auth-email"
                    type="email"
                    required
                    autoComplete="email"
                    placeholder="ornek@okul.edu.tr"
                    value={email}
                    onChange={(e) => setEmail(e.target.value)}
                    className="input-field w-full px-3.5 py-2.5 text-sm"
                  />
                </div>

                <div className="space-y-1">
                  <label htmlFor="auth-password" className="text-xs font-medium block" style={{ color: "var(--text-secondary)" }}>
                    {isEn ? "Password" : "Şifre"}
                  </label>
                  <div className="relative">
                    <input
                      id="auth-password"
                      type={showPassword ? "text" : "password"}
                      required
                      minLength={8}
                      autoComplete={mode === "signin" ? "current-password" : "new-password"}
                      placeholder={isEn ? "At least 8 characters" : "En az 8 karakter"}
                      value={password}
                      onChange={(e) => setPassword(e.target.value)}
                      className="input-field w-full px-3.5 py-2.5 pr-10 text-sm"
                    />
                    <button
                      type="button"
                      onClick={() => setShowPassword((v) => !v)}
                      aria-label={showPassword ? (isEn ? "Hide password" : "Şifreyi gizle") : isEn ? "Show password" : "Şifreyi göster"}
                      className="absolute right-1 top-1/2 -translate-y-1/2 inline-flex h-10 w-10 items-center justify-center rounded-lg"
                      style={{ color: "var(--text-muted)" }}
                    >
                      {showPassword ? <EyeOff className="h-4 w-4" strokeWidth={1.6} /> : <Eye className="h-4 w-4" strokeWidth={1.6} />}
                    </button>
                  </div>
                </div>

                {error && (
                  <div
                    role="alert"
                    className="flex items-start gap-2 rounded-lg border px-3 py-2.5 text-xs"
                    style={{ backgroundColor: "var(--bad-soft)", borderColor: "var(--bad)", color: "var(--bad)" }}
                  >
                    <AlertCircle className="h-4 w-4 shrink-0 mt-0.5" strokeWidth={1.7} />
                    <span>{error}</span>
                  </div>
                )}

                <button type="submit" disabled={loading} className="btn-primary w-full py-2.5">
                  {loading && <Loader2 className="h-4 w-4 animate-spin" />}
                  <span>
                    {mode === "signin" ? (isEn ? "Sign in" : "Giriş Yap") : isEn ? "Create account" : "Kayıt Ol"}
                  </span>
                </button>
              </form>

              <div
                className="flex flex-wrap items-center justify-between gap-2 pt-3 border-t text-xs"
                style={{ borderColor: "var(--border)", color: "var(--text-muted)" }}
              >
                <Link href={`${prefix}/privacy`} className="inline-flex items-center gap-1 underline underline-offset-2 hover:text-[var(--text)]">
                  <ShieldCheck className="h-3.5 w-3.5" strokeWidth={1.6} aria-hidden="true" />
                  <span>{isEn ? "Privacy & KVKK" : "KVKK Aydınlatma"}</span>
                </Link>
                <Link href={prefix || "/"} className="underline underline-offset-2 hover:text-[var(--text)]">
                  {isEn ? "Continue as guest (5/day)" : "Misafir devam et (günlük 5 soru)"}
                </Link>
              </div>
            </div>
          </section>
        </div>
      </main>
    </div>
  );
}
