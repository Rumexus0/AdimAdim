"use client";

import { useEffect, useState } from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { useLocale } from "next-intl";
import { AlertCircle, ArrowLeft, Eye, EyeOff, Info, Loader2 } from "lucide-react";
import { BrandMark } from "@/components/BrandMark";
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
            <span>{isEn ? "Back" : "Ana Sayfa"}</span>
          </Link>
          <SettingsMenu />
        </div>
      </header>

      <main className="flex-1 flex items-center justify-center p-4 sm:p-6">
        <div className="card w-full max-w-md p-6 sm:p-8 space-y-6 enter-rise" style={{ boxShadow: "var(--shadow-md)" }}>
          <div className="space-y-1.5 text-center">
            <h1 className="font-display text-3xl font-medium tracking-tight">
              {mode === "signin" ? (isEn ? "Sign in" : "Giriş Yap") : isEn ? "Create account" : "Hesap Oluştur"}
            </h1>
            <p className="text-sm leading-relaxed" style={{ color: "var(--text-muted)" }}>
              {isEn
                ? "Unlock 50 daily solves and save your step-by-step solutions across sessions."
                : "Günlük 50 çözüm hakkı ve çözüm geçmişini kaydetmek için hesabına giriş yap."}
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
                    {isEn ? "Google OAuth setup required" : "Google ile girişi etkinleştirmek için"}
                  </p>
                  <p>
                    {isEn ? (
                      <>
                        Add <code className="font-mono-num">GOOGLE_CLIENT_ID</code> and{" "}
                        <code className="font-mono-num">GOOGLE_CLIENT_SECRET</code> to{" "}
                        <code className="font-mono-num">frontend/.env.local</code> and restart.
                      </>
                    ) : (
                      <>
                        <code className="font-mono-num">frontend/.env.local</code> dosyasına{" "}
                        <code className="font-mono-num">GOOGLE_CLIENT_ID</code> ve{" "}
                        <code className="font-mono-num">GOOGLE_CLIENT_SECRET</code> ekleyip yeniden başlatın.
                      </>
                    )}
                  </p>
                  <p className="font-mono-num text-[11px]" style={{ color: "var(--text-muted)" }}>
                    Redirect URI: http://localhost:3000/api/auth/callback/google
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
            <button
              type="button"
              className="underline underline-offset-2 hover:text-[var(--text)]"
              onClick={() => {
                setError(null);
                setMode(mode === "signin" ? "signup" : "signin");
              }}
            >
              {mode === "signin"
                ? isEn
                  ? "No account? Sign up"
                  : "Hesabın yok mu? Kayıt ol"
                : isEn
                ? "Have an account? Sign in"
                : "Zaten hesabın var mı? Giriş yap"}
            </button>
            <Link href={prefix || "/"} className="underline underline-offset-2 hover:text-[var(--text)]">
              {isEn ? "Continue as guest" : "Misafir devam et"}
            </Link>
          </div>
        </div>
      </main>
    </div>
  );
}
