"use client";

import { useState } from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { authClient } from "@/lib/auth-client";

export default function LoginPage() {
  const router = useRouter();
  const [mode, setMode] = useState<"signin" | "signup">("signin");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [name, setName] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(false);

  const submit = async (e: React.FormEvent) => {
    e.preventDefault();
    setError(null);
    setLoading(true);
    try {
      const res =
        mode === "signin"
          ? await authClient.signIn.email({ email, password })
          : await authClient.signUp.email({ email, password, name: name || email.split("@")[0] });
      if (res.error) {
        setError(res.error.message || "İşlem başarısız.");
      } else {
        router.push("/");
      }
    } catch {
      setError("Sunucuya ulaşılamadı.");
    } finally {
      setLoading(false);
    }
  };

  return (
    <main className="min-h-screen flex items-center justify-center p-4">
      <div className="card w-full max-w-md p-6 space-y-5">
        <div className="space-y-1 text-center">
          <h1 className="text-xl font-bold">{mode === "signin" ? "Giriş Yap" : "Hesap Oluştur"}</h1>
          <p className="text-xs" style={{ color: "var(--text-muted)" }}>
            Giriş yaparak günlük 50 çözüm hakkı ve geçmiş kaydetme özelliğini açabilirsin.
          </p>
        </div>

        <form onSubmit={submit} className="space-y-3 text-sm">
          {mode === "signup" && (
            <input
              type="text"
              placeholder="Ad Soyad"
              value={name}
              onChange={(e) => setName(e.target.value)}
              className="w-full rounded-lg border px-3 py-2 bg-transparent"
              style={{ borderColor: "var(--border)" }}
            />
          )}
          <input
            type="email"
            required
            placeholder="E-posta"
            value={email}
            onChange={(e) => setEmail(e.target.value)}
            className="w-full rounded-lg border px-3 py-2 bg-transparent"
            style={{ borderColor: "var(--border)" }}
          />
          <input
            type="password"
            required
            minLength={8}
            placeholder="Şifre (en az 8 karakter)"
            value={password}
            onChange={(e) => setPassword(e.target.value)}
            className="w-full rounded-lg border px-3 py-2 bg-transparent"
            style={{ borderColor: "var(--border)" }}
          />
          {error && (
            <p className="text-xs" style={{ color: "var(--bad)" }}>
              {error}
            </p>
          )}
          <button type="submit" disabled={loading} className="btn-primary w-full">
            {loading ? "..." : mode === "signin" ? "Giriş Yap" : "Kayıt Ol"}
          </button>
        </form>

        <button
          type="button"
          className="btn-secondary w-full text-sm"
          onClick={() => authClient.signIn.social({ provider: "google", callbackURL: "/" })}
        >
          Google ile devam et
        </button>

        <div className="flex justify-between text-xs" style={{ color: "var(--text-muted)" }}>
          <button type="button" className="underline" onClick={() => setMode(mode === "signin" ? "signup" : "signin")}>
            {mode === "signin" ? "Hesabın yok mu? Kayıt ol" : "Zaten hesabın var mı? Giriş yap"}
          </button>
          <Link href="/" className="underline">
            Misafir devam et
          </Link>
        </div>
      </div>
    </main>
  );
}
